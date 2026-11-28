// SPDX-License-Identifier: GPL-3.0-or-later
// Prevents an additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    gelectrical_lib::run()
}
