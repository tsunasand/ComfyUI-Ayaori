// Ayaori Image Saverのhelpウインドウ。
//
// Repositoryの guides/saver_help.md を backend（GET /ayaori/saver_help）から読んで出す。
// 窓の作りは Profile Selector・Prompt Server の Help と共通（ui/window/help_window.js）。

import { createHelpOpener } from "../ui/window/help_window.js";

// ノードの Help ボタン（saver_node.js）から開く。openOptions は外枠（ui/window/panel.js）の open へそのまま渡す
// （Saverには設定ウインドウが無いので、今は使わない）
export const openSaverHelp = createHelpOpener({
    nodeType: "AyaoriImageSaver",
    displayName: "Ayaori Image Saver",
    route: "/ayaori/saver_help",
    logName: "saver",
});
