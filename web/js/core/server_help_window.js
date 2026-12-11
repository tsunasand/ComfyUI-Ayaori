// Ayaori Prompt Serverのhelpウインドウ。
//
// Repositoryの guides/server_help.md を backend（GET /ayaori/server_help）から読んで出す。
// 窓の作りは Profile Selector・Image Saver の Help と共通（ui/window/help_window.js）。

import { createHelpOpener } from "../ui/window/help_window.js";

// ノードの Help ボタン（server_node.js）と、Prompt Server のウインドウの見出しの下の段の Help から開く。
// openOptions.besideRect: ウインドウから開いた時、その見た目の位置
export const openServerHelp = createHelpOpener({
    nodeType: "AyaoriPromptServer",
    displayName: "Ayaori Prompt Server",
    route: "/ayaori/server_help",
    logName: "server",
});
