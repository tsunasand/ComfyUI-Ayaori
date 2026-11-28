// Ayaori Profile Managerの登録。
//
// ノードの処理は manager_node.js にある。ここでは
// ComfyUIの app と api を受け渡すだけにする（manager_node.js を app から切り離し、Nodeのtestから
// 偽のノードと偽のDOMへ当てられるようにするため）。

import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { installManagerNode, applyProfileUpdate } from "./manager_node.js";

const timerSetInterval = (fn, ms) => setInterval(fn, ms);
const timerClearInterval = (handle) => clearInterval(handle);

app.registerExtension({
    name: "Ayaori.ProfileManager",
    async setup() {
        // 実行後のbackend push（display_info、display_status、display_lora_words、prompt_source）
        api.addEventListener("ayaori.profile_update", (event) => {
            if (applyProfileUpdate(app.graph, event.detail)) app.graph?.setDirtyCanvas?.(true, false);
        });
    },
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "AyaoriProfileManager") return;
        installManagerNode(nodeType, {
            app,
            document,
            setInterval: timerSetInterval,
            clearInterval: timerClearInterval,
        });
    },
});
