// Ayaori Profile Selectorの登録。
//
// ノードの処理は selector_node.js、ウインドウは selector_window.js にある。ここでは
// ComfyUIの app と widgets を受け渡すだけにする（両fileを app から切り離し、Nodeのtestから
// 偽のノードと偽のDOMへ当てられるようにするため）。

import { app } from "../../../../scripts/app.js";
import { ComfyWidgets } from "../../../../scripts/widgets.js";
import { installSelectorNode } from "./selector_node.js";
import { createSelectorWindow } from "./selector_window.js";
import { openSelectorHelp } from "./selector_help_window.js";
import { setNodeLanguageSource, settingLanguage } from "../shared/node_language.js";

// ノード上の文（読込の結果、保存の確認）の言語。文を作る時に設定を読む
setNodeLanguageSource(() => settingLanguage(app));

function comfyLocale() {
    try {
        return app.extensionManager?.setting?.get?.("Comfy.Locale")
            ?? app.ui?.settings?.getSettingValue?.("Comfy.Locale") ?? null;
    } catch (_) {
        return null;
    }
}

let selectorWindow = null;

function openSelectorWindow(node) {
    if (!selectorWindow) {
        selectorWindow = createSelectorWindow({
            getGraph: () => app.graph,
            getCanvas: () => app.canvas,
            // 登録の応答を、送った時と同じworkflowの時だけ操作元のSelectorへ反映するため
            getWorkflow: () => app.extensionManager?.workflow?.activeWorkflow ?? null,
            getComfyLocale: comfyLocale,
            setInterval: (fn, ms) => setInterval(fn, ms),
            clearInterval: (handle) => clearInterval(handle),
            // 見出しの下のHelp。設定ウインドウの横に開く
            openHelp: openSelectorHelp,
        });
    }
    selectorWindow.open(node);
}

app.registerExtension({
    name: "Ayaori.ProfileSelector",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "AyaoriProfileSelector") return;
        installSelectorNode(nodeType, {
            app,
            ComfyWidgets,
            document,
            openWindow: openSelectorWindow,
            openHelp: openSelectorHelp,
        });
    },
});
