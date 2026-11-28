// 共通の登録入口: 配色、status欄等が使うappの登録、読込時の表示。
import { app } from "../../../../scripts/app.js";
import { GAP_TYPE, addGapBefore, firstVisibleWidget, setLayoutApp, vueNodesEnabled } from "./node_layout.js";

// Vue表示の余りの配り方で、appを渡さない部品（status欄等）が設定を読めるよう一度登録する。
// このfileは共通（shared）の登録入口で、どのグループの構成でも読み込まれるので、ここで登録する
// （以前は補助ノードの画面をまとめて登録していた集約ファイルにあった）
setLayoutApp(app);

console.log("==========================================");
console.log("Ayaori JS loaded");
console.log("==========================================");

// Ayaori Profile Selector（読込、保存、thumbnail、Size Selectorの候補同期、Managerのpreview、ウインドウ）は
// selector_node.js、selector_window.js、profile_selector.js へ移した。旧Preset Editorのノードは削除し、
// presetの編集はSelectorのウインドウの「プリセット」tabへ統合した。

// Ayaori Profile Manager（LoRA trigger word、ayaori.profile_update、ウインドウ）は
// manager_lora_words.js、manager_node.js、profile_manager.js へ移した。

// ── Node Colors: title=#3D3D3D, body=#292929 ──
const NODE_COLOR_TARGETS = [
    "AyaoriProfileManager", "AyaoriProfileSelector",
    "AyaoriUniversalLoader", "AyaoriSettingsReceiver",
    "AyaoriPromptServer", "AyaoriPromptReceiver",
    "AyaoriScaleCalc",
    "AyaoriMultiSeed", "AyaoriTextCleaner",
    "AyaoriImageSaver", "AyaoriLazySwitch4",
    "AyaoriLazySwitch3x3", "AyaoriLazySwitch2x3",
    "AyaoriSizeSelector", "AyaoriTextConcat",
    "AyaoriValueByBoolean", "AyaoriCompareValue",
    "AyaoriShowAnything", "AyaoriList", "AyaoriListExtractor",
    "AyaoriWireBreaker", "AyaoriPromptExtractor"
];

app.registerExtension({
    name: "Ayaori.NodeColors",
    
    getCustomWidgets(app) {
        return {};
    },

    nodeCreated(node) {
        // AyaoriProfileManager の大きさは manager_node.js、AyaoriProfileSelector は selector_node.js が決める
        // （ウインドウ方式へ移行）
        // AyaoriPromptServer の大きさは server_node.js が決める（ウインドウ方式へ移行）
        if (!NODE_COLOR_TARGETS.includes(node.comfyClass)) return;
        node.color = "#3D3D3D";
        node.bgcolor = "#292929";
        // frontend は nodeCreated を各ノードの onNodeCreated より前に呼ぶ。onNodeCreated で足す欄・隠す欄・決める大きさが
        // 揃った後に見るため、作る処理が全部終わった後（microtask）に回す。workflowの読込かどうかは今の時点で控える
        // （読込の印は、後で下ろされる）
        const configuring = Boolean(app.configuringGraph);
        Promise.resolve().then(() => {
            try {
                addPinGap(node);
                if (!configuring) fitPlacedSize(node);
            } catch (error) {
                console.warn("[Ayaori] node layout failed", error);
            }
        });
        // 欄を少し後に足すノード（Ayaori List Extractorのstatus欄、Ayaori Size Selectorの候補の欄。どちらも100ms後）が
        // あるので、新しく置いた時は後でもう一度だけ高さを確かめる（広げるだけ。実機で List Extractor が12px足りなかった）
        if (!configuring) {
            setTimeout(() => {
                try { fitPlacedSize(node); }
                catch (error) { console.warn("[Ayaori] node layout failed", error); }
            }, PLACED_REFIT_DELAY_MS);
        }
    },
});

// canvas表示では、ピンの列と最初の欄の間に余白を置く（どのAyaoriのノードも同じ見た目にする。Vue表示では置かない）。
// 自分で置いているノード（Profile Manager・Profile Selector・Prompt Server・Size Selector・Settings Receiver）には
// 足さない。余白は保存しないので、workflowの読込で置いても値の並びは変わらない
function addPinGap(node) {
    const first = firstVisibleWidget(node);
    if (!first) return;
    const before = node.widgets[node.widgets.indexOf(first) - 1];
    if (before?.type === GAP_TYPE) return;
    addGapBefore(node, first, { app });
}

// frontend の置いた時の幅（computeSize）はタイトルの分を「タイトルの高さ＋文字の幅＋高さの1/3」で取るが、タイトルを
// 描く時は「幅 − タイトルの高さ×2」に収まらないと省略する（frontend 1.59.6、実機で測定）。幅がタイトルで決まる
// ノード（Text Concat・Show Anything）はタイトルが見切れるので、描く時に収まる幅まで広げる
function titleWidth(node) {
    const ctx = app.canvas?.ctx;
    if (!ctx || typeof ctx.measureText !== "function" || !node.title) return 0;
    const font = ctx.font;
    ctx.font = node.titleFontStyle || font;
    const width = Number(ctx.measureText(String(node.title)).width) || 0;
    ctx.font = font;
    return width + 2 * (globalThis.LiteGraph?.NODE_TITLE_HEIGHT ?? 30);
}

// 新しく置いた時の大きさ。広げるだけで縮めない（使う人の大きさを変えるのは置いた時だけ）。
// 高さは中身（computeSize）が収まる高さ以上にする（frontend の置いた時の高さは、最後の欄の下の分だけ足りない）
export function fitPlacedSize(node) {
    if (!node?.size || typeof node.setSize !== "function") return false;
    const table = vueNodesEnabled(app) ? { ...INITIAL_WIDTHS, ...VUE_INITIAL_WIDTHS } : INITIAL_WIDTHS;
    const content = typeof node.computeSize === "function" ? node.computeSize() : null;
    const width = Math.max(Number(node.size[0]) || 0, table[node.comfyClass] || 0, titleWidth(node));
    const height = Math.max(Number(node.size[1]) || 0, Number(content?.[1]) || 0);
    if (width === node.size[0] && height === node.size[1]) return false;
    node.setSize([width, height]);
    return true;
}

// 新しく置いた時に高さを確かめ直すまでの時間（欄を100ms後に足すノードより後）
const PLACED_REFIT_DELAY_MS = 200;

// 置いた時の幅。Multi Seed は欄の名前（modifier_seed_1 等）と16桁の seed（control_after_generate が出す最大の桁）が
// 並んで読める幅（2026-11-28 実機で測定）。workflowの読込では保存した大きさを使い、使う人が後で変えるのも自由
export const INITIAL_WIDTHS = Object.freeze({
    AyaoriMultiSeed: 350,
});

// Vue表示の時だけの置いた時の幅。Vue表示の2択ボタン（BOOLEANの label_on／label_off）は欄名の横に並び、
// 既定の幅（270）では文字が切れる。値は実機のVue表示で文字が切れなくなった幅にフォントの差の余裕20を足したもの。
// canvas表示では270で切れない（2026-11-28 実機）。Vue表示は保証外だが、今までの見た目は保つ
export const VUE_INITIAL_WIDTHS = Object.freeze({
    AyaoriListExtractor: 450,
    AyaoriPromptExtractor: 400,
});
