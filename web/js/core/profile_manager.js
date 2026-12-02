// Ayaori Control Centerの登録。
//
// ノードの処理は manager_node.js にある。ここでは
// ComfyUIの app を受け渡すだけにする（manager_node.js を app から切り離し、Nodeのtestから
// 偽のノードと偽のDOMへ当てられるようにするため）。

import { app } from "../../../../scripts/app.js";
import { installManagerNode } from "./manager_node.js";

const timerSetInterval = (fn, ms) => setInterval(fn, ms);
const timerClearInterval = (handle) => clearInterval(handle);

app.registerExtension({
    name: "Ayaori.ProfileManager",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "AyaoriControlCenter") return;
        installManagerNode(nodeType, {
            app,
            document,
            setInterval: timerSetInterval,
            clearInterval: timerClearInterval,
        });
    },
});
