// 通知の部品の登録。中身は notice.js にある。ここでは ComfyUI の api と toast を渡すだけにする
// （notice.js を app から切り離し、Nodeのtestから偽物へ当てられるようにするため）。
// toast は表示の時に引く（extensionManager は起動の途中で用意されるため）。

import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { installNotice } from "./notice.js";

app.registerExtension({
    name: "Ayaori.Notice",
    setup() {
        installNotice({ api, toast: { add: (message) => app.extensionManager?.toast?.add?.(message) } });
    },
});
