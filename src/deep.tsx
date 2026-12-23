import {
  DropdownItem,
  ButtonItem,
  PanelSection,
  PanelSectionRow as Row,
  ToggleField,
} from "@decky/ui";
import { useEffect, useState } from "react";
import type { Choice } from "./ai";
import type { Catalog } from "./models";
import { Provider } from "./provider";
import { rpc, type SavedScreen } from "./rpc";
import { layoutStatus, type Status } from "./session";

/** Setup of the model that learns which lines of a screen belong together. */
export function DeepAnalysis({
  enabled,
  toggle,
  linked,
  value,
  change,
  catalog,
  automatic,
}: {
  enabled: boolean;
  toggle: (on: boolean) => void;
  linked: boolean;
  value: Choice;
  change: (value: Choice) => void;
  catalog: Catalog;
  automatic: boolean;
}) {
  return (
    <>
      <PanelSection title="Deep analysis">
        <Row>
          <ToggleField
            label="Deep analysis"
            description={
              automatic
                ? "Choose Learn this screen during play to teach the model how to group text."
                : "A model learns each new screen once. Later readings reuse its layout."
            }
            checked={enabled}
            onChange={toggle}
          />
        </Row>
      </PanelSection>
      {enabled && !linked && (
        <Provider layout value={value} change={change} catalog={catalog} local="" />
      )}
    </>
  );
}

/** Progress of the learned layout during a session. */
export function LayoutTools({
  layout,
  automatic,
  enabled,
}: {
  layout: NonNullable<Status["layout"]>;
  automatic: boolean;
  enabled: boolean;
}) {
  const [message, setMessage] = useState("");
  const relearn = () =>
    void rpc("learn_layout")
      .then((done) =>
        setMessage(
          done
            ? automatic
              ? "Return to the game to learn this screen."
              : "The next command learns this screen again."
            : "Not available now.",
        ),
      )
      .catch(() => setMessage("Not available now."));
  return (
    <PanelSection title="Deep analysis">
      {layout.screen && (
        <Row>
          <div>{`Screen · ${layout.screen}`}</div>
        </Row>
      )}
      {layout.skip && (
        <Row>
          <div>Translation is off for this screen.</div>
        </Row>
      )}
      {enabled && (
        <>
          <Row>
            <div role="status">{layoutStatus(layout, automatic)}</div>
          </Row>
          <Row>
            <ButtonItem
              layout="below"
              description={message || "Use this if the text is grouped badly."}
              disabled={layout.state === "learning"}
              onClick={relearn}
            >
              {automatic ? "Learn this screen" : "Learn again"}
            </ButtonItem>
          </Row>
        </>
      )}
    </PanelSection>
  );
}

const units = [
  { data: "paragraph", label: "One block" },
  { data: "line", label: "Separate labels" },
  { data: "ignore", label: "Do not translate" },
] as const;

export function Screens({ app }: { app: number }) {
  const [screens, setScreens] = useState<SavedScreen[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let stale = false;
    void rpc("screens", app)
      .then((value) => {
        if (!stale) setScreens(value);
      })
      .catch(() => {
        if (!stale) setError("Could not load screens.");
      });
    return () => {
      stale = true;
    };
  }, [app]);
  async function save(next: SavedScreen[]) {
    setBusy(true);
    setError("");
    try {
      if (await rpc("save_screens", app, next)) setScreens(next);
      else setError("Could not save screens.");
    } catch {
      setError("Could not save screens.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {error && (
        <Row>
          <div role="status">{error}</div>
        </Row>
      )}
      {screens.map((screen, i) => {
        const edit = (patch: Partial<SavedScreen>) =>
          void save(screens.map((s, n) => (n === i ? { ...s, ...patch } : s)));
        return (
          <PanelSection key={i} title={screen.name || `Screen ${i + 1}`}>
            <Row>
              <ToggleField
                label="Translate this screen"
                disabled={busy}
                checked={!screen.skip}
                onChange={(on) => edit({ skip: !on })}
              />
            </Row>
            {screen.zones.map((zone, j) => (
              <Row key={j}>
                <DropdownItem
                  label={zone.name || `Zone ${j + 1}`}
                  disabled={busy}
                  selectedOption={zone.unit}
                  rgOptions={[...units]}
                  onChange={({ data }) =>
                    edit({
                      zones: screen.zones.map((z, n) => (n === j ? { ...z, unit: data } : z)),
                    })
                  }
                />
              </Row>
            ))}
            <Row>
              <ButtonItem
                disabled={busy}
                onClick={() => void save(screens.filter((_, n) => n !== i))}
              >
                Forget this screen
              </ButtonItem>
            </Row>
          </PanelSection>
        );
      })}
    </>
  );
}
