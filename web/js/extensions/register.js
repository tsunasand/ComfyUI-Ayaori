// Extensionsグループの登録入口:
// Ayaori Size Selector、Ayaori Scale Calc、Ayaori Image Saver、Ayaori LoRA Loader。
// （Ayaori Universal Loader・Ayaori Settings Receiverの画面は、それぞれのfileが自分で登録する）
import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { attachStatus, showExecutionErrors } from "../shared/node_status.js";
import { addGapBefore, firstVisibleWidget } from "../shared/node_layout.js";
import { downstreamSizeSelectors, isSizeSelector, refreshSizeSelectorCandidates } from "../shared/size_candidates.js";
import { LANGUAGE_SETTING_ID, resolveLanguage } from "../ui/window/i18n.js";
import { installSaverNode } from "./saver_node.js";
import { openSaverHelp } from "./saver_help_window.js";
import { installLoraLoaderNode } from "./lora_loader_node.js";

// ── Ayaori Size Selector UI ──
// 候補はAyaori Size Selector自身が、自分の ayaori_pipe の上流の1つのAyaori Profile Selectorの
// target_resolutions から取りに行く（size_candidates.js）。取りに行くのは、新しく置いた時、上流の線をつないだ・
// 外した時（線の両端のノードへ送られる onConnectionsChange）、workflowの読込完了時（afterConfigureGraph）。
// 読込の途中（app.configuringGraph）の値では取らない。候補の選択欄（下の resolution_select の作り直し）が
// できる前に頼まれた時は、作った後に取りに行く。
// 最小幅は候補の一番長い文字（番号2桁、8192x8192、比）が収まる幅。canvas表示は computeSize で下限を取り
// （LiteGraphはノードを広げ縮めする時に computeSize で下限を取る）、置いた時の幅もこれ以上にする。
const SIZE_SELECTOR_MIN_WIDTH = 330;
// 線の変化はまとめて1回にする（線のつなぎ替えでは外す・つなぐの event が続けて届く）
const CANDIDATE_FETCH_DELAY_MS = 30;

function settingValue(id) {
    try {
        return app.extensionManager?.setting?.get?.(id) ?? app.ui?.settings?.getSettingValue?.(id);
    } catch (_) {
        return undefined;
    }
}

function nodeLanguage() {
    return resolveLanguage({ setting: settingValue(LANGUAGE_SETTING_ID), comfyLocale: settingValue("Comfy.Locale") });
}

function fetchSizeCandidates(node) {
    if (node.ayaoriComboReady === false) {
        node.ayaoriFetchPending = true;
        return;
    }
    node.ayaoriFetchPending = false;
    if (!node.ayaoriResultStatus) node.ayaoriResultStatus = attachStatus(node, { name: "result_status" });
    refreshSizeSelectorCandidates(node, { language: nodeLanguage() });
    node.onResize?.(node.size);
    node.graph?.setDirtyCanvas?.(true, false);
}

const pendingSizeFetches = new Set();
let sizeFetchTimer = null;
function scheduleSizeFetch(nodes) {
    for (const n of nodes) pendingSizeFetches.add(n);
    if (sizeFetchTimer !== null || pendingSizeFetches.size === 0) return;
    sizeFetchTimer = setTimeout(() => {
        sizeFetchTimer = null;
        const nodes = [...pendingSizeFetches];
        pendingSizeFetches.clear();
        for (const n of nodes) {
            // 消されたノードは取りに行かない
            if (n.graph && Array.isArray(n.graph.nodes) && !n.graph.nodes.includes(n)) continue;
            try { fetchSizeCandidates(n); }
            catch (error) { console.warn("[Ayaori] Size Selector candidates failed", error); }
        }
    }, CANDIDATE_FETCH_DELAY_MS);
}

app.registerExtension({
    name: "Ayaori.SizeSelectorCandidates",
    // 上流の線の変化は、線の両端のノード（Ayaori Size Selector自身とは限らない。間の Manager、Lazy Switch 等）に
    // 届くので、どのノードでも受けて、その下流のAyaori Size Selectorに取りに行かせる。他のノードの種類（prototype）は
    // 変えず、作られたノードごとに包む
    nodeCreated(node) {
        if (!node || node.ayaoriSizeConnectionsHooked) return;
        node.ayaoriSizeConnectionsHooked = true;
        const original = node.onConnectionsChange;
        node.onConnectionsChange = function () {
            const result = original ? original.apply(this, arguments) : undefined;
            try {
                if (!app.configuringGraph) scheduleSizeFetch(downstreamSizeSelectors(this));
            } catch (error) {
                console.warn("[Ayaori] Size Selector candidates failed", error);
            }
            return result;
        };
    },
    // workflowの読込完了時（全ノードの値と線が揃った後）
    async afterConfigureGraph() {
        for (const node of app.graph?.nodes || []) {
            if (isSizeSelector(node)) fetchSizeCandidates(node);
        }
    },
});

app.registerExtension({
    name: "Ayaori.SizeSelector",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriSizeSelector") {
            // 最小幅（canvas表示）。使う人の大きさは変えず、広げ縮めの下限だけを返す
            const originalComputeSize = nodeType.prototype.computeSize;
            nodeType.prototype.computeSize = function() {
                const size = originalComputeSize
                    ? originalComputeSize.apply(this, arguments)
                    : [this.size?.[0] ?? 0, this.size?.[1] ?? 0];
                return [Math.max(Number(size?.[0]) || 0, SIZE_SELECTOR_MIN_WIDTH), size?.[1] ?? 0];
            };

            const onNodeCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const r = onNodeCreated?.apply(this, arguments);
                const node = this;
                // 読込の途中で作られたノードは、読込完了時（afterConfigureGraph）に取りに行く
                const placing = !app.configuringGraph;
                node.ayaoriComboReady = false;
                // canvas表示では出力pinの列と最初のwidgetの間に余白を置く（Vue表示では置かない）
                addGapBefore(node, firstVisibleWidget(node), { app });
                // 候補を取れない理由もここに出すので、status欄は置いた時に作る
                if (!node.ayaoriResultStatus) node.ayaoriResultStatus = attachStatus(node, { name: "result_status" });
                // 実行がこのノードで止まったら（latent_from_image で画像が無い等）、その理由をstatus欄に出す
                showExecutionErrors(api, node, (message) => {
                    if (!node.ayaoriResultStatus) node.ayaoriResultStatus = attachStatus(node, { name: "result_status" });
                    node.ayaoriResultStatus.setText(message);
                    node.graph?.setDirtyCanvas?.(true, true);
                });
                // 新しく置いた時の大きさ（最小幅以上、status欄が収まる高さ）。workflowの読込では、この後に
                // frontend が保存した大きさを入れる
                if (node.size && typeof node.setSize === "function") {
                    const min = node.computeSize?.() || [SIZE_SELECTOR_MIN_WIDTH, node.size[1]];
                    node.setSize([Math.max(node.size[0], SIZE_SELECTOR_MIN_WIDTH, Number(min[0]) || 0),
                                  Math.max(node.size[1], Number(min[1]) || 0)]);
                }

                setTimeout(() => {
                    const resIdx = node.widgets.findIndex(w => w.name === "resolution_select");
                    if (resIdx !== -1) {
                        const oldW = node.widgets[resIdx];
                        const savedValue = oldW.value || "1: 1024x1024 (1:1)";
                        if (oldW.inputEl) oldW.inputEl.remove();
                        node.widgets.splice(resIdx, 1);
                        
                        const combo = node.addWidget("combo", "resolution_select", savedValue, function(v){}, {values:[savedValue]});
                        // frontendがPythonの display_name から付けたラベル（Profile Size）を引き継ぐ。
                        // 文字列はここに書かない（表示名の出所はPythonの定義1か所）
                        combo.label = oldW.label;
                        
                        const newIdx = node.widgets.indexOf(combo);
                        if (newIdx !== -1 && newIdx !== resIdx) {
                            node.widgets.splice(newIdx, 1);
                            node.widgets.splice(resIdx, 0, combo);
                        }
                    }
                    
                    const localSelect = (node.widgets || []).find(w => w.name === "local_preset_select");
                    const widthW = (node.widgets || []).find(w => w.name === "width");
                    const heightW = (node.widgets || []).find(w => w.name === "height");
                    
                    function updateWidthHeightState() {
                        if (localSelect && widthW && heightW) {
                            if (localSelect.value === "Custom") {
                                // Enable editing
                            } else {
                                // Disable editing if you want
                            }
                        }
                    }
                    
                    if (localSelect) {
                        const origCb = localSelect.callback;
                        localSelect.callback = function(v) {
                            if (origCb) origCb.apply(this, arguments);
                            updateWidthHeightState();
                        };
                        updateWidthHeightState();
                    }

                    // 候補の選択欄ができた。新しく置いた時と、その前に頼まれていた時はここで取りに行く
                    node.ayaoriComboReady = true;
                    if (placing || node.ayaoriFetchPending) fetchSizeCandidates(node);
                }, 100);
                return r;
            };
            
            // 実行結果はノード中央への重ね描きをやめ、widgetの並びの一番下のstatus欄に出す
            // （出力pinの名前と重ならないように）
            const onExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                onExecuted?.apply(this, arguments);

                if (message && message.values && message.values.length >= 3) {
                    const [w, h, b, swapped] = message.values;
                    const rows = [`Size: ${w}×${h}`, `Batch Size: ${b}`];
                    if (swapped) rows.push("(Swapped Dimensions)");
                    if (!this.ayaoriResultStatus) this.ayaoriResultStatus = attachStatus(this, { name: "result_status" });
                    this.ayaoriResultStatus.setText(rows.join("\n"));
                    this.graph?.setDirtyCanvas(true, true);
                }
            };
        }
    }
});

// ── Extension 3: AyaoriScaleCalc Dimension Display ──
app.registerExtension({
    name: "Ayaori.ScaleCalc",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriScaleCalc") {
            // 実行結果はノード中央への重ね描きをやめ、widgetの並びの一番下のstatus欄に出す
            const onExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                if (onExecuted) onExecuted.apply(this, arguments);
                if (message && message.values && message.values.length >= 5) {
                    const v = message.values;
                    // Labeled rows: Size, Tile, Pad+Ratio
                    const rows = [
                        `Size: ${v[0]}×${v[1]}`,
                        `Tile: ${v[2]}×${v[3]}`,
                        `Pad: ${v[4]}` + (v[5] !== undefined ? `  Ratio: ${v[5]}` : ""),
                    ];
                    if (!this.ayaoriResultStatus) this.ayaoriResultStatus = attachStatus(this, { name: "result_status" });
                    this.ayaoriResultStatus.setText(rows.join("\n"));
                    this.graph?.setDirtyCanvas(true, true);
                }
            };
        }
    }
});

// ── Extension 5: AyaoriImageSaver Filename Display ──
// ノードの処理は saver_node.js、Helpの窓は saver_help_window.js にある。ここでは ComfyUI の
// app と api を受け渡すだけにする（Nodeのtestから偽のノードへ当てるため）。
// 旧版の strip_local_paths の灰色は、Python側でこの欄が無くなるので消した
app.registerExtension({
    name: "Ayaori.ImageSaver",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriImageSaver") {
            installSaverNode(nodeType, { app, api, openHelp: openSaverHelp, document });
        }
    }
});

// ── Extension 6: AyaoriLoraLoader Status ──
// ノードの処理は lora_loader_node.js にある。ここでは ComfyUI の api と document を受け渡すだけにする
app.registerExtension({
    name: "Ayaori.LoraLoader",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name === "AyaoriLoraLoader") {
            installLoraLoaderNode(nodeType, { api, document });
        }
    }
});
