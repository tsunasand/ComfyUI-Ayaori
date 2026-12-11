// Ayaori Prompt Serverの登録。
//
// ノードの処理は server_node.js、ウインドウは server_window.js にある。ここでは
// ComfyUIの app と api を受け渡すだけにする（server_node.js を app から切り離し、
// Nodeのtestから偽のノードへ当てられるようにするため）。

import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { installServerNode } from "./server_node.js";
import { openServerWindow } from "./server_window.js";
import { openServerHelp } from "./server_help_window.js";
import { setNodeLanguageSource, settingLanguage } from "../shared/node_language.js";

// 確認文の言語（profile_selector.js と同じ関数を渡す。どちらが先に読まれても同じ値）
setNodeLanguageSource(() => settingLanguage(app));

app.registerExtension({
    name: "Ayaori.PromptServer",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "AyaoriPromptServer") return;
        installServerNode(nodeType, {
            app,
            api,   // 実行で止まった理由をstatus欄へ
            document,
            fetchApi: (url, options) => api.fetchApi(url, options),
            openWindow: openServerWindow,
            openHelp: openServerHelp,
            // 上書き前の確認
            confirm: (message) => window.confirm(message),
            setTimeout: (fn, ms) => setTimeout(fn, ms),
        });
    },
});
