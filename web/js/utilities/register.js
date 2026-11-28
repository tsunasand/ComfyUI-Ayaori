// Utilitiesグループの登録入口: Ayaori Multi Seed、
// Ayaori Show Anything、Ayaori List、Ayaori List Extractor、Ayaori Wire Breaker。
import { app } from "../../../../scripts/app.js";
import { ComfyWidgets } from "../../../../scripts/widgets.js";
import { bindStatusWidget, setupStatusWidget } from "../shared/node_status.js";
import { installShowAnythingNode } from "./show_anything_node.js";

// 実行結果を出す表示欄。値の欄（保存する）を1つだけ作り、status欄（保存しない "<名前>_view"）に値を出す。
// 既にあればそれを返す（読込や実行で欄を増やさない）
function ensureDisplayWidget(node, name, options, app) {
    if (!node.widgets) node.widgets = [];
    let widget = node.widgets.find(w => w.name === name);
    if (!widget) {
        widget = ComfyWidgets["STRING"](node, name, ["STRING", options], app).widget;
        widget.value = "";
        setupStatusWidget(widget, undefined, node);
    }
    return widget;
}

// ── Extension 4: AyaoriMultiSeed Display ──
// 表示欄（値の欄 output_seed_display は保存する。表示は status欄）は置いた時に作る。実行の時に作ると、workflowの
// 読込で保存した値が欄の無い位置へ当たって捨てられ、実行のたびに onResize でノードが伸びた。
// 値の欄は従来どおり入力の後ろに置く（既存のworkflowの値の並びと同じ）。実行では値だけ替え、ノードの大きさは変えない
app.registerExtension({
    name: "Ayaori.MultiSeed",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriMultiSeed") {
            const onNodeCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = onNodeCreated?.apply(this, arguments);
                ensureDisplayWidget(this, "output_seed_display", { multiline: false }, app);
                return result;
            };

            const onExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                onExecuted?.apply(this, arguments);

                if (message && message.text && message.text.length >= 3) {
                    const textWidget = ensureDisplayWidget(this, "output_seed_display", { multiline: false }, app);
                    textWidget.value = "Seed 1: " + message.text[0] + "  |  Seed 2: " + message.text[1] + "  |  Seed 3: " + message.text[2];
                    app.graph.setDirtyCanvas(true, false);
                }
            };
        }
    }
});

// ── Extension 6: AyaoriShowAnything Display ──
// ノードの処理は show_anything_node.js にある。表示欄は ComfyWidgets.STRING（multiline）で作る
app.registerExtension({
    name: "Ayaori.ShowAnything",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriShowAnything") {
            installShowAnythingNode(nodeType, {
                app,
                createTextWidget: (node, name) =>
                    ComfyWidgets["STRING"](node, name, ["STRING", { multiline: true }], app).widget,
            });
        }
    }
});

// ── Extension 7: AyaoriList Display ──
// 表示欄は置いた時に作る（Ayaori Multi Seedと同じ理由）。値の欄 list_status_display は text の後ろ
app.registerExtension({
    name: "Ayaori.List",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriList") {
            const onNodeCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const result = onNodeCreated?.apply(this, arguments);
                ensureDisplayWidget(this, "list_status_display", { multiline: false, readonly: true }, app);
                return result;
            };

            const onExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                onExecuted?.apply(this, arguments);

                if (message && message.list_status && message.list_status.length > 0) {
                    const textWidget = ensureDisplayWidget(this, "list_status_display", { multiline: false, readonly: true }, app);
                    textWidget.value = message.list_status[0];
                    app.graph.setDirtyCanvas(true, false);
                }
            };
        }
    }
});

// ── Extension 7b: AyaoriListExtractor Status Display ──
app.registerExtension({
    name: "Ayaori.ListExtractor",
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name === "AyaoriListExtractor") {
            // display_status は隠して値と保存を残し、共通のstatus欄（行数に制限なく折り返す）に出す
            function setupExtractorStatus(node, widget) {
                bindStatusWidget(node, widget);
            }

            const onConfigure = nodeType.prototype.onConfigure;
            nodeType.prototype.onConfigure = function() {
                onConfigure?.apply(this, arguments);
                const textWidget = this.widgets?.find(w => w.name === "display_status");
                if (textWidget) {
                    setupExtractorStatus(this, textWidget);
                }
                // Fix widget value corruption from old workflow saves (widget index shift)
                const fixes = [
                    { name: "List_Number", fallback: 1, check: v => isNaN(Number(v)) || v === "" || v === null || v === undefined },
                    { name: "seed", fallback: 0, check: v => isNaN(Number(v)) || v === "" || v === null || v === undefined },
                    { name: "ignore_numbers", fallback: "", check: v => typeof v === "boolean" || (v != null && typeof v !== "string" && isNaN(Number(v))) },
                    { name: "display_status", fallback: "", check: v => typeof v !== "string" },
                    { name: "output_lora", fallback: false, check: v => typeof v === "string" && v !== "" && v !== "true" && v !== "false" },
                ];
                for (const fix of fixes) {
                    const w = this.widgets?.find(w => w.name === fix.name);
                    if (w != null && fix.check(w.value)) {
                        w.value = fix.fallback;
                    }
                }
            };

            const onNodeCreated = nodeType.prototype.onNodeCreated;
            nodeType.prototype.onNodeCreated = function() {
                const r = onNodeCreated ? onNodeCreated.apply(this, arguments) : undefined;
                setTimeout(() => {
                    const statusW = (this.widgets || []).find(w => w.name === "display_status");
                    if (statusW) {
                        setupExtractorStatus(this, statusW);
                    }
                }, 100);
                return r;
            };

            const onExecuted = nodeType.prototype.onExecuted;
            nodeType.prototype.onExecuted = function(message) {
                onExecuted?.apply(this, arguments);

                if (message && message.list_extractor_status && message.list_extractor_status.length > 0) {
                    const statusText = message.list_extractor_status[0];
                    const statusWidget = (this.widgets || []).find(w => w.name === "display_status");
                    if (statusWidget) {
                        setupExtractorStatus(this, statusWidget);
                        statusWidget.value = statusText;
                        if (statusWidget.inputEl) {
                            statusWidget.inputEl.value = statusText;
                        }
                    }
                    
                    this.onResize?.(this.size);
                    app.graph.setDirtyCanvas(true, false);
                }
            };
        }
    }
});

// ── Ayaori Wire Breaker ──
// OFF + "Stop Output Value" 時: キュー時に生成された API プロンプトを後処理し、
// ブレーカーの下流入力を各ノード自身のウィジェット値へ差し替える（未接続と同じ状態を再現）。
// OFF + "Stop Downstream" は Python 側 (ExecutionBlocker) で完結するため JS では何もしない。
function applyWireBreakers(graph, output) {
    // 旧型 Reroute ノードを経由した接続も末端まで辿る
    const collectTargets = (node, slot, visited, results) => {
        const out = node.outputs && node.outputs[slot];
        if (!out || !out.links) return;
        for (const linkId of out.links) {
            const link = graph.links[linkId];
            if (!link) continue;
            const target = graph.getNodeById(link.target_id);
            if (!target) continue;
            if (target.type === "Reroute" && !visited.has(target.id)) {
                visited.add(target.id);
                collectTargets(target, 0, visited, results);
            } else {
                results.push({ target, inputName: target.inputs?.[link.target_slot]?.name });
            }
        }
    };

    for (const node of graph._nodes) {
        if (node.type !== "AyaoriWireBreaker") continue;
        const swW = (node.widgets || []).find(w => w.name === "switch");
        const modeW = (node.widgets || []).find(w => w.name === "off_mode");
        if (!swW || swW.value !== false) continue;
        if (!modeW || modeW.value !== "Stop Output Value") continue;

        const results = [];
        for (let slot = 0; slot < (node.outputs || []).length; slot++) {
            collectTargets(node, slot, new Set(), results);
        }
        for (const { target, inputName } of results) {
            const entry = output[String(target.id)];
            if (!inputName || !entry || !entry.inputs) continue;
            // ピン化されたウィジェットなら、そのウィジェット値へ差し替え
            const widget = (target.widgets || []).find(w => w.name === inputName);
            if (widget) {
                entry.inputs[inputName] = widget.value;
                continue;
            }
            // 純粋ピン: optional なら入力を削除して未接続扱い、required は差し替え不能のためパススルー
            const optDef = target.constructor?.nodeData?.input?.optional;
            if (optDef && inputName in optDef) {
                delete entry.inputs[inputName];
            } else {
                console.warn(`AyaoriWireBreaker: required pin '${inputName}' (node #${target.id}) cannot be reverted; passing through.`);
            }
        }
    }
}

app.registerExtension({
    name: "Ayaori.WireBreaker",
    async setup() {
        const origGraphToPrompt = app.graphToPrompt;
        app.graphToPrompt = async function(...args) {
            const res = await origGraphToPrompt.apply(this, args);
            try {
                if (res && res.output) {
                    applyWireBreakers(args[0] || app.graph, res.output);
                }
            } catch (e) {
                console.error("AyaoriWireBreaker: revert hook error", e);
            }
            return res;
        };
    },
    async beforeRegisterNodeDef(nodeType, nodeData, app) {
        if (nodeData.name !== "AyaoriWireBreaker") return;

        // OFF 時はノード色を赤系に変えて遮断中を明示
        const updateBreakerColor = (node) => {
            const swW = (node.widgets || []).find(w => w.name === "switch");
            const off = swW && swW.value === false;
            node.color = off ? "#5a1f1f" : "#3D3D3D";
            node.bgcolor = off ? "#3a1414" : "#292929";
            node.setDirtyCanvas(true, true);
        };

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function() {
            const r = onNodeCreated ? onNodeCreated.apply(this, arguments) : undefined;
            const nodeRef = this;
            const swW = (this.widgets || []).find(w => w.name === "switch");
            if (swW) {
                const origCallback = swW.callback;
                swW.callback = function() {
                    if (origCallback) origCallback.apply(this, arguments);
                    updateBreakerColor(nodeRef);
                };
            }
            return r;
        };

        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function() {
            const r = onConfigure ? onConfigure.apply(this, arguments) : undefined;
            updateBreakerColor(this);
            return r;
        };
    }
});
