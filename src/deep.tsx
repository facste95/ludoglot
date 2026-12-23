import { ButtonItem, PanelSection, PanelSectionRow as Row, ToggleField } from "@decky/ui";
import { useState } from "react";
import type { Choice } from "./ai";
import type { Catalog } from "./models";
import { Provider } from "./provider";
import { rpc } from "./rpc";
import { layoutStatus, type Status } from "./session";

/** Setup of the model that learns which lines of a screen belong together. */
export function DeepAnalysis({
  enabled,
  toggle,
  linked,
  value,
  change,
  catalog,
  layouts,
}: {
  enabled: boolean;
  toggle: (on: boolean) => void;
  linked: boolean;
  value: Choice;
  change: (value: Choice) => void;
  catalog: Catalog;
  layouts: number;
}) {
  const learned = layouts === 1 ? "1 layout learned" : `${layouts} layouts learned`;
  return (
    <>
      <PanelSection title="Deep analysis">
        <Row>
          <ToggleField
            label="Deep analysis"
            description={
              "An AI model learns the layout of each new screen, to group its text before translation. " +
              `Later commands reuse it without a request.${layouts ? ` ${learned}.` : ""}`
            }
            checked={enabled}
            onChange={toggle}
          />
        </Row>
      </PanelSection>
      {enabled && !linked && <Provider layout value={value} change={change} catalog={catalog} local="" />}
    </>
  );
}

/** Progress of the learned layout during a session. */
export function LayoutTools({ layout }: { layout: NonNullable<Status["layout"]> }) {
  const [message, setMessage] = useState("");
  const relearn = () =>
    void rpc("learn_layout")
      .then((done) => setMessage(done ? "The next command learns this screen again." : "Not available now."))
      .catch(() => setMessage("Not available now."));
  return (
    <PanelSection title="Deep analysis">
      <Row>
        <div role="status">{layoutStatus(layout)}</div>
      </Row>
      <Row>
        <ButtonItem
          layout="below"
          description={message || "Use this if the text is grouped badly."}
          disabled={layout.state === "learning"}
          onClick={relearn}
        >
          Learn layout again
        </ButtonItem>
      </Row>
    </PanelSection>
  );
}
