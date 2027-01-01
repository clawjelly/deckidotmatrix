import {
  ButtonItem,
  DropdownItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  TextField,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { FaTh } from "react-icons/fa";

type RGB = [number, number, number];
interface Device { address: string; name: string; rssi: number }
interface Settings {
  address: string;
  name: string;
  auto_connect: boolean;
  brightness: number;
  default: {
    mode: string; clock_style: number; clock_date: boolean; clock_24h: boolean;
    color: RGB; text: string; text_mode: number; speed: number;
  };
  game: {
    enabled: boolean; mode: string; text_mode: number; speed: number;
    color: RGB; revert_on_exit: boolean; duration: number;
  };
}

const getSettings = callable<[], Settings>("get_settings");
const saveSettings = callable<[Settings], Settings>("save_settings");
const scan = callable<[], Device[]>("scan");
const connect = callable<[string, string], boolean>("connect");
const disconnect = callable<[], boolean>("disconnect");
const status = callable<[], { connected: boolean; address: string; name: string }>("status");
const screen = callable<[boolean], boolean>("screen");
const setBrightness = callable<[number], boolean>("set_brightness");
const setClock = callable<[number, boolean, boolean, RGB], boolean>("set_clock");
const applyDefault = callable<[], boolean>("apply_default");
const gameStarted = callable<[number, string], boolean>("game_started");
const gameStopped = callable<[], boolean>("game_stopped");

const COLORS: { label: string; data: RGB }[] = [
  { label: "White", data: [255, 255, 255] },
  { label: "Red", data: [255, 0, 0] },
  { label: "Green", data: [0, 255, 0] },
  { label: "Blue", data: [0, 0, 255] },
  { label: "Cyan", data: [0, 255, 255] },
  { label: "Yellow", data: [255, 255, 0] },
  { label: "Magenta", data: [255, 0, 255] },
  { label: "Orange", data: [255, 128, 0] },
  { label: "Very dark gray", data: [24, 24, 24] },
];
const colorIdx = (c: RGB) => Math.max(0, COLORS.findIndex((x) => x.data.join() === c.join()));
const opts = (labels: string[]) => labels.map((label, data) => ({ label, data }));
const TEXT_MODES = [
  { label: "Static", data: 0 }, { label: "Scroll left", data: 1 }, { label: "Scroll right", data: 2 },
  { label: "Scroll up", data: 3 }, { label: "Scroll down", data: 4 }, { label: "Blink", data: 5 },
  { label: "Fade", data: 6 }, { label: "Tetris", data: 7 }, { label: "Fill", data: 8 },
];
const CLOCK_STYLES = [
  "Default", "Christmas", "Racing", "Inverted Full Screen",
  "Animated Hourglass", "Frame 1", "Frame 2", "Frame 3",
];
const DEFAULT_MODES = [
  { label: "Clock", data: "clock" }, { label: "Solid color", data: "color" },
  { label: "Text", data: "text" }, { label: "Display off", data: "off" }, { label: "Leave as is", data: "none" },
];
const GAME_MODES = [
  { label: "Game name", data: "name" }, { label: "Game logo (Steam games)", data: "logo" },
  { label: "Game icon", data: "icon" },
  { label: "Do nothing", data: "none" },
];

function Content() {
  const [s, setS] = useState<Settings | null>(null);
  const [connected, setConnected] = useState(false);
  const [devices, setDevices] = useState<Device[]>([]);
  const [busy, setBusy] = useState("");

  const refresh = async () => setConnected((await status()).connected);
  useEffect(() => { getSettings().then(setS); refresh(); }, []);
  if (!s) return <PanelSection title="iDotMatrix">Loading…</PanelSection>;

  const update = (fn: (x: Settings) => void) => {
    const n = JSON.parse(JSON.stringify(s)) as Settings;
    fn(n);
    setS(n);
    return saveSettings(n);
  };
  // Clock options are sent to the display as soon as they change.
  const updateClock = async (fn: (d: Settings["default"]) => void) => {
    const d = (await update((x) => fn(x.default))).default;
    if (connected) await run("clock", () => setClock(d.clock_style, d.clock_date, d.clock_24h, d.color));
  };
  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label);
    try { await fn(); } catch (e) { toaster.toast({ title: "iDotMatrix", body: String(e) }); }
    setBusy("");
    refresh();
  };

  return (
    <>
      <PanelSection title="Connection">
        <PanelSectionRow>
          <div>{connected ? `Connected: ${s.name || s.address}` : s.address ? `Not connected (${s.name || s.address})` : "No device set up"}</div>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!!busy} onClick={() => run("scan", async () => setDevices(await scan()))}>
            {busy === "scan" ? "Scanning…" : "Scan for displays"}
          </ButtonItem>
        </PanelSectionRow>
        {devices.map((d) => (
          <PanelSectionRow key={d.address}>
            <ButtonItem layout="below" disabled={!!busy}
              onClick={() => run("connect", async () => { await connect(d.address, d.name); const n = await getSettings(); setS(n); })}>
              Connect to {d.name} ({d.rssi} dBm)
            </ButtonItem>
          </PanelSectionRow>
        ))}
        {s.address && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={!!busy}
              onClick={() => run("toggle", async () => { connected ? await disconnect() : await connect("", ""); })}>
              {connected ? "Disconnect" : "Reconnect"}
            </ButtonItem>
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ToggleField label="Connect on startup" checked={s.auto_connect} onChange={(v) => update((x) => { x.auto_connect = v; })} />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Display">
        <PanelSectionRow>
          <SliderField label="Brightness" min={5} max={100} step={5} value={s.brightness} showValue
            onChange={(v) => { update((x) => { x.brightness = v; }); if (connected) setBrightness(v).catch(() => {}); }} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!connected} onClick={() => run("on", () => screen(true))}>Screen on</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!connected} onClick={() => run("off", () => screen(false))}>Screen off</ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="Default look">
        <PanelSectionRow>
          <DropdownItem label="Mode" rgOptions={DEFAULT_MODES} selectedOption={s.default.mode}
            onChange={(o) => update((x) => { x.default.mode = o.data; })} />
        </PanelSectionRow>
        {s.default.mode === "clock" && (
          <>
            <PanelSectionRow>
              <DropdownItem label="Clock style" rgOptions={opts(CLOCK_STYLES)}
                selectedOption={s.default.clock_style} onChange={(o) => updateClock((d) => { d.clock_style = o.data; })} />
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField label="Show date" checked={s.default.clock_date} onChange={(v) => updateClock((d) => { d.clock_date = v; })} />
            </PanelSectionRow>
            <PanelSectionRow>
              <ToggleField label="24 hour" checked={s.default.clock_24h} onChange={(v) => updateClock((d) => { d.clock_24h = v; })} />
            </PanelSectionRow>
          </>
        )}
        {s.default.mode === "text" && (
          <>
            <PanelSectionRow>
              <TextField label="Text" value={s.default.text} onChange={(e) => update((x) => { x.default.text = e.target.value; })} />
            </PanelSectionRow>
            <PanelSectionRow>
              <DropdownItem label="Animation" rgOptions={TEXT_MODES} selectedOption={s.default.text_mode}
                onChange={(o) => update((x) => { x.default.text_mode = o.data; })} />
            </PanelSectionRow>
          </>
        )}
        {(s.default.mode === "clock" || s.default.mode === "color" || s.default.mode === "text") && (
          <PanelSectionRow>
            <DropdownItem label="Color" rgOptions={COLORS.map((c, i) => ({ label: c.label, data: i }))}
              selectedOption={colorIdx(s.default.color)} onChange={(o) => s.default.mode === "clock"
                ? updateClock((d) => { d.color = COLORS[o.data].data; })
                : update((x) => { x.default.color = COLORS[o.data].data; })} />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!connected} onClick={() => run("apply", applyDefault)}>Apply default now</ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="When a game starts">
        <PanelSectionRow>
          <ToggleField label="Enabled" checked={s.game.enabled} onChange={(v) => update((x) => { x.game.enabled = v; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem label="Show" rgOptions={GAME_MODES} selectedOption={s.game.mode}
            onChange={(o) => update((x) => { x.game.mode = o.data; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem label="Name animation" rgOptions={TEXT_MODES} selectedOption={s.game.text_mode}
            onChange={(o) => update((x) => { x.game.text_mode = o.data; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <DropdownItem label="Name color" rgOptions={COLORS.map((c, i) => ({ label: c.label, data: i }))}
            selectedOption={colorIdx(s.game.color)} onChange={(o) => update((x) => { x.game.color = COLORS[o.data].data; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <TextField label="Timer in seconds (0 = forever)" mustBeNumeric value={String(s.game.duration)}
            onChange={(e) => update((x) => { x.game.duration = parseInt(e.target.value, 10) || 0; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Back to default when game exits" checked={s.game.revert_on_exit}
            onChange={(v) => update((x) => { x.game.revert_on_exit = v; })} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={!connected} onClick={() => run("test", () => gameStarted(620, "Portal 2"))}>
            Test with "Portal 2"
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => {
  const sc = (window as any).SteamClient;
  const reg = sc?.GameSessions?.RegisterForAppLifetimeNotifications?.((n: { unAppID: number; bRunning: boolean }) => {
    const name = (window as any).appStore?.GetAppOverviewByAppID?.(n.unAppID)?.display_name ?? `App ${n.unAppID}`;
    const p = n.bRunning ? gameStarted(n.unAppID, name) : gameStopped();
    p.catch(() => {});
  });

  return {
    name: "iDotMatrix",
    titleView: <div className={staticClasses.Title}>iDotMatrix</div>,
    content: <Content />,
    icon: <FaTh />,
    onDismount() {
      reg?.unregister?.();
    },
  };
});
