import { definePlugin } from "@decky/api";
import { PanelSection } from "@decky/ui";

export default definePlugin(() => ({
  name: "TranslateGame",
  icon: <span>TG</span>,
  content: <PanelSection />,
}));
