// SPDX-License-Identifier: GPL-3.0-or-later
// Promise-based app dialogs: the unsaved-work question and the browser path
// prompt. Workflows await them; App.vue renders the dialogs from this state.
import { reactive } from "vue";
import type { LinkRequest } from "../components/LinkReferencesDialog.vue";
import type { PathRequest } from "../services/native";

export type UnsavedChoice = "save" | "discard" | "cancel";

interface DialogState {
  unsaved: { names: string[]; resolve: (choice: UnsavedChoice) => void } | null;
  path: { request: PathRequest; resolve: (path: string | null) => void } | null;
  about: boolean;
  /** Connect an AI assistant (MCP connection details). */
  connect: boolean;
  recent: boolean;
  shortcuts: boolean;
  renumber: boolean;
  saveBlock: boolean;
  link: LinkRequest | null;
}

const state = reactive<DialogState>({
  unsaved: null,
  path: null,
  about: false,
  connect: false,
  recent: false,
  shortcuts: false,
  renumber: false,
  saveBlock: false,
  link: null,
});

export function useDialogs() {
  function askUnsaved(names: string[]): Promise<UnsavedChoice> {
    state.unsaved?.resolve("cancel");
    return new Promise((resolve) => {
      state.unsaved = { names, resolve };
    });
  }

  function answerUnsaved(choice: UnsavedChoice) {
    const pending = state.unsaved;
    state.unsaved = null;
    pending?.resolve(choice);
  }

  function askPath(request: PathRequest): Promise<string | null> {
    state.path?.resolve(null);
    return new Promise((resolve) => {
      state.path = { request, resolve };
    });
  }

  function answerPath(path: string | null) {
    const pending = state.path;
    state.path = null;
    pending?.resolve(path && path.trim() ? path.trim() : null);
  }

  return { state, askUnsaved, answerUnsaved, askPath, answerPath };
}
export type DialogActions = ReturnType<typeof useDialogs>;
