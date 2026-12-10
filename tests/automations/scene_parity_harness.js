// Runs the dashboard's own scene builder on a home read from stdin.
const fs = require("fs");
const vm = require("vm");
const path = require("path");
const root = path.join(__dirname, "..", "..", "static", "js");
const read = name => fs.readFileSync(path.join(root, name), "utf8");

function pick(source, name) {
  const match = source.match(new RegExp(`^function ${name}\\([\\s\\S]*?^}`, "m"));
  if (!match) throw new Error(`missing function ${name}`);
  return match[0];
}

const actions = read("dashboard-actions.js");
const render = read("dashboard-render.js");
const code = [
  ...["dashboardBool", "dashboardTapoChildID", "dashboardTapoChildName",
    "dashboardTapoChildLooksLikeLight", "dashboardExpandTapoExtenderClients"].map(n => pick(render, n)),
  ...["dashboardHomeBool", "dashboardHomeCleanLightingMode", "dashboardHomeClientRoom", "dashboardHomeClientName",
    "dashboardHomeLightingModeConfig", "dashboardHomeLightingTargetKey", "dashboardHomeLightingChoiceIsPreset",
    "dashboardHomeLightingClientSupportsPreset", "dashboardHomeIsPowerLightingClient",
    "dashboardHomeLightingPowerClients", "dashboardHomeLightingIncludedPowerClients",
    "dashboardHomeLightingIndividualPowerClients", "dashboardHomeLightingGroupedPowerClients",
    "dashboardHomeLightingGroupedIndividualPowerClients", "dashboardHomeLightingStoredChoice",
    "dashboardHomeLightingChoiceProfile", "dashboardHomeLightingDefaultRoomChoice",
    "dashboardHomeLightingDefaultDeviceChoice", "dashboardHomeLightingChoiceForRoom",
    "dashboardHomeLightingChoiceForClient", "dashboardHomeResolveTapoCommandPayload", "dashboardHomeHasTapoRole",
    "dashboardHomeIsLight", "dashboardHomeRoomPowerEnabled", "dashboardHomeLightingSchemes",
    "dashboardHomeLightingSchemeForKey", "dashboardHomeLightingDeviceKey", "dashboardHomeLightingRoomKey",
    "dashboardHomeBuiltinLightingPreset", "dashboardHomeLightingPresetForClient",
    "normalizeDashboardHomeWhiteSaturation", "dashboardHomeWhiteHueFromKelvin",
    "dashboardHomeLightingPresetCommandsForClient", "dashboardHomeLightingCommandsForChoice",
    "dashboardHomeConfiguredLightingModeCommands"].map(n => pick(actions, n))
].join("\n");

const input = JSON.parse(fs.readFileSync(0, "utf8"));
const context = { window: { TAPO_LIGHTING_STATE: input.state }, S: {} };
vm.createContext(context);
vm.runInContext(code, context);
context.S.currentClients = context.dashboardExpandTapoExtenderClients(input.clients);
process.stdout.write(JSON.stringify(context.dashboardHomeConfiguredLightingModeCommands(input.mode)));
