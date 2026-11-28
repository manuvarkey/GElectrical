// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright 2026 Manu Varkey
//
// The backend must never outlive the shell (packaging section 5):
//
// * Linux: PR_SET_PDEATHSIG makes the kernel signal the child when the
//   thread that spawned it exits, so the child is spawned from a dedicated
//   thread that lives as long as the process (see `Spawner`).
// * Windows: the child joins a job object with KILL_ON_JOB_CLOSE; the job
//   handle closes when the shell exits or crashes, killing the backend and
//   any process it started (the WeasyPrint executable).
// * Everywhere: the backend exits at end of input, which also happens when
//   the shell dies and its end of the stdin pipe closes.

use std::io;
use std::process::{Child, Command};
use std::sync::mpsc;
use std::thread;

type SpawnRequest = (Command, mpsc::Sender<io::Result<Child>>);

/// Long-lived thread that spawns backend processes (PR_SET_PDEATHSIG is tied
/// to the spawning thread, not the process).
pub struct Spawner {
    sender: mpsc::Sender<SpawnRequest>,
}

impl Spawner {
    pub fn new() -> Self {
        let (sender, receiver) = mpsc::channel::<SpawnRequest>();
        thread::Builder::new()
            .name("backend-spawner".into())
            .spawn(move || {
                for (mut command, reply) in receiver {
                    let _ = reply.send(command.spawn());
                }
            })
            .expect("backend spawner thread");
        Spawner { sender }
    }

    pub fn spawn(&self, mut command: Command) -> io::Result<Child> {
        configure(&mut command);
        let (reply, result) = mpsc::channel();
        self.sender
            .send((command, reply))
            .map_err(|_| io::Error::other("backend spawner stopped"))?;
        result
            .recv()
            .map_err(|_| io::Error::other("backend spawner stopped"))?
    }
}

#[cfg(target_os = "linux")]
fn configure(command: &mut Command) {
    use std::os::unix::process::CommandExt;
    let parent = unsafe { libc::getpid() };
    unsafe {
        command.pre_exec(move || {
            if libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM) != 0 {
                return Err(io::Error::last_os_error());
            }
            // The parent may have died between fork and prctl
            if libc::getppid() != parent {
                libc::_exit(1);
            }
            Ok(())
        });
    }
}

#[cfg(windows)]
fn configure(command: &mut Command) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    command.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(not(any(target_os = "linux", windows)))]
fn configure(_command: &mut Command) {}

/// Windows job object that kills its processes when the shell exits.
#[cfg(windows)]
pub struct KillOnClose {
    handle: windows_sys::Win32::Foundation::HANDLE,
}

#[cfg(windows)]
unsafe impl Send for KillOnClose {}
#[cfg(windows)]
unsafe impl Sync for KillOnClose {}

#[cfg(windows)]
impl KillOnClose {
    pub fn new() -> io::Result<Self> {
        use windows_sys::Win32::System::JobObjects::{
            CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
            JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        };
        unsafe {
            let handle = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if handle.is_null() {
                return Err(io::Error::last_os_error());
            }
            let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            let ok = SetInformationJobObject(
                handle,
                JobObjectExtendedLimitInformation,
                &info as *const _ as *const std::ffi::c_void,
                std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            );
            if ok == 0 {
                let error = io::Error::last_os_error();
                windows_sys::Win32::Foundation::CloseHandle(handle);
                return Err(error);
            }
            Ok(KillOnClose { handle })
        }
    }

    pub fn assign(&self, child: &Child) -> io::Result<()> {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::System::JobObjects::AssignProcessToJobObject;
        let ok = unsafe { AssignProcessToJobObject(self.handle, child.as_raw_handle() as _) };
        if ok == 0 {
            return Err(io::Error::last_os_error());
        }
        Ok(())
    }
}

#[cfg(windows)]
impl Drop for KillOnClose {
    fn drop(&mut self) {
        unsafe {
            windows_sys::Win32::Foundation::CloseHandle(self.handle);
        }
    }
}
