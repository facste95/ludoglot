import {
  ButtonItem,
  DialogButton,
  Focusable,
  Navigation,
  PanelSectionRow as Row,
  SidebarNavigation,
  ToggleField,
} from "@decky/ui";
import { useEffect, useState } from "react";
import { ContextOptions, Look, Timings } from "./advanced";
import { AreaSettings, WhenToTranslate } from "./area";
import { TranslationCache } from "./cache";
import { ModelChoices } from "./choices";
import { Glossary } from "./glossary";
import { type Catalog, Models, names } from "./models";
import { cancelArea, chooseArea, useEdit } from "./picker";
import { hasEffort, Provider } from "./provider";
import { Select } from "./select";
import type { Controller } from "./session";
import { type Setup, useSetup } from "./setup";
import { Shortcuts } from "./shortcuts";
import { backToGame, navigate } from "./steam";
import { accents, Card, Icon, muted, singleLine } from "./theme";

declare const LUDOGLOT_VERSION: string;
export const settingsRoute = "/ludoglot/settings";

const icons = {
  Model: "M12 2 2 7l10 5 10-5z M2 12l10 5 10-5 M2 17l10 5 10-5",
  Reading: "M8 3H3v5 M16 3h5v5 M21 16v5h-5 M8 21H3v-5 M7 9h10 M7 14h7",
  Look: "M3 19 9 4l6 15 M5 14h8 M21 19v-8h-3a4 4 0 0 0 0 8h3",
  Keys: "M2 5h20v14H2z M6 10h1 M11 10h1 M16 10h1 M8 15h8",
  Words: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
};
type Section = keyof typeof icons;

/** Steam knows a section by its address only: without one, none but the first can be opened. */
const address = (section: Section) => `${settingsRoute}/${section.toLowerCase()}`;

export function settingsPage(controller: Controller) {
  // Behind a game or the panel the page can still be mounted.
  let restart: (() => void) | undefined;
  function open(section: Section, replace = !!restart) {
    navigate(address(section), replace);
    restart?.();
    Navigation.CloseSideMenus();
  }
  function Page() {
    const setup = useSetup(controller, true);
    const { game, session, warning, error, reload, catalog, failure, profile } = setup;
    const [opening, reset] = useState(0);
    useEffect(() => {
      // Go to Model also closes a list still open behind Quick Access.
      restart = () => reset((n) => n + 1);
      return () => {
        restart = undefined;
      };
    }, []);
    function content(title: Section) {
      if (session.active)
        return (
          <div role="status">Translation is running. Stop it in the panel to change settings.</div>
        );
      if (error)
        return (
          <ButtonItem layout="below" description={error} onClick={reload}>
            Reload saved profile
          </ButtonItem>
        );
      if (!catalog || (game.id && !profile))
        return <div role="status">{failure || "Loading…"}</div>;
      return (
        <div style={{ "--ludo-accent": accents[title] } as React.CSSProperties}>
          {warning && <div role="alert">{warning}</div>}
          {failure && <div role="status">{failure}</div>}
          <SectionContent
            key={`${game.id}-${opening}`}
            title={title}
            controller={controller}
            setup={setup}
            catalog={catalog}
          />
          <small style={{ color: muted }}>{`Ludoglot ${LUDOGLOT_VERSION}`}</small>
        </div>
      );
    }
    const sections: Section[] = game.id ? ["Model", "Reading", "Look", "Keys", "Words"] : ["Model"];
    return (
      <Focusable
        style={{ height: "100%" }}
        onCancelActionDescription="Back"
        onCancelButton={(event) => {
          event.stopPropagation();
          backToGame();
        }}
      >
        <SidebarNavigation
          title={
            <div style={{ minWidth: 0, maxWidth: "9em" }}>
              <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Icon />
                Ludoglot
              </span>
              <span
                style={{
                  ...singleLine,
                  fontSize: "0.65em",
                  fontWeight: 400,
                  color: muted,
                  marginTop: 4,
                }}
              >
                {game.name}
              </span>
            </div>
          }
          showTitle
          disableRouteReporting
          pages={sections.map((title) => ({
            title,
            route: address(title),
            icon: (
              <span style={{ display: "flex", color: accents[title] }}>
                <Icon path={icons[title]} />
              </span>
            ),
            content: content(title),
          }))}
        />
      </Focusable>
    );
  }
  return { open, Page };
}

type Props = { setup: Setup; catalog: Catalog };
function SectionContent({
  title,
  controller,
  setup,
  catalog,
}: Props & { title: Section; controller: Controller }) {
  const { config, profile, change, options } = setup;
  const editing = useEdit();
  if (title === "Model") return <Model setup={setup} catalog={catalog} />;
  if (!profile) return null;
  switch (title) {
    case "Reading":
      return editing ? (
        <ButtonItem layout="below" onClick={() => cancelArea()}>
          Cancel selection
        </ButtonItem>
      ) : (
        <>
          <Card title="When to translate">
            <WhenToTranslate config={config} change={change} detailed />
          </Card>
          <Timings {...options} manual={!!(config.manual || config.onInput)} />
          <AreaSettings
            config={config}
            change={change}
            edit={() => void chooseArea(controller, profile.id, config)}
          />
        </>
      );
    case "Look":
      return <Look {...options} anonymous={config.glossary === 0} />;
    case "Keys":
      return (
        <Card title="Bindings">
          <Shortcuts config={config} change={change} />
        </Card>
      );
    case "Words":
      return <Words setup={setup} catalog={catalog} controller={controller} />;
  }
}

function Model({ setup, catalog }: Props) {
  const {
    profile,
    config,
    ai,
    options,
    canLink,
    allowJoint,
    updateRole,
    unsaved,
    required,
    installer,
  } = setup;
  const [advanced, setAdvanced] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [downloadModel, setDownloadModel] = useState(config.model);
  const downloads = (
    <>
      {profile && (
        <Card title="Files">
          {Array.from(required).map((id) => (
            <Models key={id} catalog={catalog} model={id} installer={installer} />
          ))}
        </Card>
      )}
      <Card title="Catalog">
        <DialogButton
          {...{ "aria-expanded": expanded }}
          style={{ width: "100%" }}
          onClick={() => setExpanded(!expanded)}
        >
          Other downloads
        </DialogButton>
        {expanded && (
          <>
            <Row>
              <Select
                label="Download model"
                selectedOption={downloadModel}
                rgOptions={[...Object.keys(catalog.models), "ocr-only"].map((data) => ({
                  data,
                  label: names[data] ?? data,
                }))}
                onChange={(o) => setDownloadModel(o.data)}
              />
            </Row>
            {(!profile || !required.has(downloadModel)) && (
              <Models
                key={downloadModel}
                catalog={catalog}
                model={downloadModel}
                installer={installer}
              />
            )}
          </>
        )}{" "}
      </Card>
    </>
  );
  if (!profile) return downloads;
  return (
    <ModelChoices ai={ai} allowJoint={allowJoint} updateRole={updateRole} catalog={catalog}>
      {downloads}
      <Provider
        advanced={advanced}
        setAdvanced={setAdvanced}
        value={ai.translation}
        unsaved={unsaved.has(ai.translation.provider)}
        change={(v) => updateRole("translation", v)}
      />
      {ai.translation.provider === "google" && (
        <Card title="Usage">
          <Row>
            <Select
              label="Character limit per session"
              description="Counts attempted characters from Start to Stop. Google's monthly usage is separate."
              selectedOption={ai.googleLimit}
              rgOptions={[1000, 10000, 50000, 100000, 0].map((data) => ({
                data,
                label: data ? data.toLocaleString() : "Unlimited",
              }))}
              onChange={({ data }) => options.change({ googleLimit: data })}
            />
          </Row>
        </Card>
      )}
      {!ai.linked && (
        <Provider
          analysis
          advanced={advanced}
          setAdvanced={hasEffort(ai.translation) ? undefined : setAdvanced}
          value={ai.analysis}
          unsaved={unsaved.has(ai.analysis.provider)}
          change={(v) => updateRole("analysis", v)}
        />
      )}
      {canLink && (
        <Card title="Sharing">
          <Row>
            <ToggleField
              label="One model for everything"
              checked={!!ai.linked}
              onChange={(linked) => options.change({ linked })}
            />
          </Row>
        </Card>
      )}
      <ContextOptions {...options} />
    </ModelChoices>
  );
}

function Words({ controller, setup, catalog }: Props & { controller: Controller }) {
  const { game, profile, config, change, savedRules } = setup;
  if (!profile || !game.id) return null;
  const picks = controller.picks;
  const glossary = config.glossary ?? game.id;
  const proposals =
    picks?.game === glossary && picks?.source === config.source && picks?.target === config.target
      ? picks
      : undefined;
  return (
    <>
      <Card title="Profile">
        <Row>
          <Select
            label="Glossary profile"
            selectedOption={glossary}
            rgOptions={[
              { data: game.id, label: `Automatic · ${game.name}` },
              { data: 0, label: "No profile" },
              ...(catalog.profiles ?? [])
                .filter((n) => n !== game.id)
                .map((data) => ({ data, label: `Steam · ${data}` })),
            ]}
            onChange={(v) => change({ glossary: v.data })}
          />
        </Row>
      </Card>
      {glossary !== 0 && <TranslationCache id={profile.id} />}
      {glossary !== 0 && profile.rules && (
        <Glossary
          key={[game.id, glossary, config.source, config.target].join("-")}
          automatic={profile.automatic}
          id={glossary}
          gameId={game.id}
          picks={proposals?.terms}
          onAccept={(name) => {
            delete proposals?.terms[name];
          }}
          source={config.source}
          target={config.target}
          initial={profile.rules}
          onSave={() => controller.setConsent(false)}
          onSaved={savedRules}
        />
      )}
    </>
  );
}
