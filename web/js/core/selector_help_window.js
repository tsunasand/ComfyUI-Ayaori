// Ayaori Profile Selectorのhelpウインドウ。
//
// Repositoryの guides/selector_help.md を backend（GET /ayaori/selector_help）から読んで出す。
// 窓の作りは Image Saver・Prompt Server の Help と共通（ui/window/help_window.js）。

import { createHelpOpener } from "../ui/window/help_window.js";

// openOptions.besideRect: 設定ウインドウから開いた時、その見た目の位置
export const openSelectorHelp = createHelpOpener({
    nodeType: "AyaoriProfileSelector",
    displayName: "Ayaori Profile Selector",
    route: "/ayaori/selector_help",
    logName: "selector",
});
