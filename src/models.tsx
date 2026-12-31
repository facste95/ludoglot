import { ButtonItem, DialogButton, Focusable, PanelSectionRow as Row } from "@decky/ui";
import { useEffect, useState } from "react";
import { cancelLabel, type Lacks, size, small, space } from "./action";
import { localNames } from "./ai";
import { languageName } from "./languages";
import { rpc } from "./rpc";
import type { Controller } from "./session";

type Artifact = { present?: boolean; name: string; url: string; size: number };
export type Catalog = {
  /** The language that the installed files are for. */
  source: string;
  profiles?: number[];
  sources: Record<string, string>;
  targets: Record<string, string>;
  models: Record<string, Artifact & { installed: boolean; needed: number; lacks?: Lacks }>;
  busy: string;
  message: string;
  messageModel: string;
  progress: number;
  common: Artifact[];
  ocr: { size: number; needed: number; installed: boolean; lacks?: Lacks };
  free: number;
};

export const names: Record<string, string> = {
  "ocr-only": "Text recognition",
  ...localNames,
};
export function catalogItem(catalog: Catalog, model: string) {
  return model === "ocr-only" ? catalog.ocr : catalog.models[model];
}

const POLL_MS = 500;
export function createCatalog(changed: () => void) {
  let catalog: Catalog | undefined;
  let failure = "";
  let pending: "command" | "refresh" | undefined;
  let error:
    | {
        model: string;
        install: boolean;
        previous?: string;
        message: string;
      }
    | undefined;
  let viewers = 0;
  let timer: ReturnType<typeof setTimeout>;
  let revision = 0;
  let source = "en";

  function stopPolling() {
    clearTimeout(timer);
    revision++;
  }
  function watch() {
    viewers++;
    // A view that opens over the other one also shows what changed since the last reading.
    if (pending !== "command") {
      stopPolling();
      void read();
    }
    return () => {
      if (--viewers === 0) stopPolling();
    };
  }
  /** Each language has its own small file, so what is installed depends on it. */
  function follow(language: string) {
    if (source === language) return;
    source = language;
    if (pending === "command" || !viewers) return;
    stopPolling();
    void read();
  }
  async function run(model: string, remove = false) {
    if (pending) return;
    // Only a catalog read started after this command can unlock the buttons.
    stopPolling();
    pending = "command";
    changed();
    const target = {
      previous: catalog?.messageModel === model ? catalog.message : undefined,
      model: catalog?.busy || model,
      install: !remove && !catalog?.busy,
    };
    try {
      const ok = remove
        ? await rpc("uninstall", model)
        : catalog?.busy
          ? await rpc("cancel_install")
          : await rpc("install", model, source);
      error = ok ? undefined : { ...target, message: "Command unavailable." };
    } catch {
      error = { ...target, message: "Check the connection to Decky." };
    } finally {
      pending = "refresh";
      if (viewers) void read();
    }
  }
  async function read() {
    const token = revision;
    try {
      const next = await rpc("catalog", source);
      if (token !== revision) return;
      pending = undefined;
      catalog = next;
      failure = "";
      // A lost install reply can be overtaken by the final result as well as by progress.
      if (error?.install) {
        const finished =
          next.messageModel === error.model && next.message && next.message !== error.previous;
        if (next.busy === error.model || finished) error = undefined;
      }
    } catch {
      if (token !== revision) return;
      failure = "Reconnecting to catalog…";
    }
    if (catalog?.busy || failure) timer = setTimeout(read, POLL_MS);
    changed();
  }
  function issue(model: string) {
    if (error?.model === (catalog?.busy || model)) return error.message;
    if (!catalog || catalog.busy || catalog.messageModel !== model) return failure;
    return ["Installation complete", "Model removed"].includes(catalog.message)
      ? ""
      : catalog.message;
  }
  return {
    watch,
    follow,
    snapshot: () => ({ catalog, failure, installer: { pending: !!pending, issue, run } }),
  };
}

export function useCatalog(controller: Controller, visible: boolean) {
  controller.catalog ??= createCatalog(controller.settingsChanged);
  const shared = controller.catalog;
  useEffect(() => (visible ? shared.watch() : undefined), [shared, visible]);
  return { ...shared.snapshot(), follow: shared.follow };
}

type Props = {
  catalog: Catalog;
  model: string;
  installer: ReturnType<typeof useCatalog>["installer"];
};
export function Models({ catalog, model, installer }: Props) {
  const { pending, issue, run } = installer;
  const [confirm, setConfirm] = useState("");
  const item = catalogItem(catalog, model);
  const busy = catalog.busy;
  function action(remove = false) {
    setConfirm("");
    void run(model, remove);
  }
  const summary = !item
    ? ""
    : item.installed
      ? `Installed · ${size(item.size)}`
      : space(item.needed, catalog.free);
  const compact = { minWidth: 0, width: "auto", padding: "6px 12px" };
  const removable = item && "present" in item && !!item.present && !busy;
  return (
    <Row>
      <Focusable
        flow-children="horizontal"
        style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}
      >
        <div style={{ marginRight: "auto" }}>
          <strong>{names[model] ?? model}</strong>
          {item?.installed && !busy && (
            <div style={{ fontSize: "0.86em" }}>{issue(model) || summary}</div>
          )}
        </div>
        {item?.installed && !busy && (
          <DialogButton style={compact} disabled={pending} onClick={() => action()}>
            Verify
          </DialogButton>
        )}
        {removable && (
          <DialogButton
            style={compact}
            disabled={pending}
            onClick={() => (confirm === model ? action(true) : setConfirm(model))}
          >
            {confirm === model ? "Confirm removal" : "Remove"}
          </DialogButton>
        )}
        {removable && confirm === model && (
          <DialogButton style={compact} onClick={() => setConfirm("")}>
            Cancel removal
          </DialogButton>
        )}
      </Focusable>
      {(busy || !item?.installed) && (
        <ButtonItem
          layout="below"
          onClick={() => action()}
          disabled={pending || (!busy && (!item || item.needed > catalog.free))}
          description={
            issue(model) ||
            (busy || (catalog.messageModel === model && catalog.message === "Model removed")
              ? catalog.message
              : summary)
          }
        >
          {busy
            ? cancelLabel(catalog.progress)
            : small(item, languageName(catalog.source))?.label || "Download and install"}
        </ButtonItem>
      )}
    </Row>
  );
}
