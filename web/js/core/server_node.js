// Ayaori Prompt Serverのノード。
//
// ノード上に残すのは Random_Prompt、seed と control_after_generate、
// 状態表示、positive と negative、ウインドウを開くボタン、Helpボタン、thumbnailの表示だけ。
// それ以外のwidgetは隠し、値と保存はwidgetに残す。編集はウインドウ
// （server_window.js）で行う。
//
// ComfyUIのappをimportしない。必要なものは installServerNode の deps で受け取る
// （Nodeのtestから偽のノードへ当てるため）。画像のURLを作る api だけはimportする。
// canvasの描画処理だけが扱う機能に頼らず、canvas表示とVue表示のどちらでも動く。
//
// 上書きの前の確認: Random_Prompt の切替で、未保存の positive 等を確認なしに失わない
// （server_overwrite_guard.js）。
// 確認を伴う操作の完了は node.ayaoriGuardPending（Promise）で待てる。

import { api } from "../../../../scripts/api.js";
import { FIELDS, beginOperation, checkBeforeOverwrite, randomQuestion } from "./server_overwrite_guard.js";
import { applyModelFamilyLock, takeFirstFamilyOnCreate } from "./model_family_source.js";
import { bindStatusWidget, showExecutionErrors } from "../shared/node_status.js";
import { addGapBefore, applySectionLabel, firstVisibleWidget, hideWidget, holdMinHeightInVue, makeFlexible, vueNodesEnabled } from "../shared/node_layout.js";

export const HIDDEN_WIDGETS = Object.freeze([
    "model_family", "content_rating", "delimiter",
    "folder_layer_1", "folder_layer_2", "folder_layer_3",
    "prompt_name", "sample_image", "memo",
]);

const MULTILINE_LABELS = { prompt_text: "Positive Prompt", negative_prompt: "Negative Prompt" };
// Vue表示: ノード上でも編集するため、複数行入力に最小の高さを持たせる。伸び縮みする欄にし、
// ノードを伸ばした分が入力欄にも分かれるようにした（computeSize で固定すると伸びない）
const MULTILINE_MIN_HEIGHT = { prompt_text: 100, negative_prompt: 100 };
// canvas表示: 複数行入力はノードの余りを配る対象から外し、欄ごとの高さを持つ（2026-11-28）。
// 余りを等分すると、ノードを伸ばしてもthumbnailには余りの一部しか入らず、縦長の画像がとても小さかった。
// ノードを伸ばすとthumbnailとstatus欄だけが伸びる（Ayaori Profile Selectorと同じ）。入力欄の高さは入力欄の標準の伸縮
// （CSS の resize: vertical。Ayaori Profile Selectorの窓の入力欄と同じ見た目と操作）で使う人が変え、ノードごとに
// properties へ保存する（workflowに入る）。frontend が毎回書き直すのは入力欄の外側の入れ物の高さで、入力欄の高さ
// （標準の伸縮が書く style.height）は書き直さない（2026-11-28 実機）。その差を読んで保存する高さを変える
export const PROMPT_HEIGHTS_KEY = "ayaori_prompt_heights";
// 既定は160（見出しの22pxを除いて9行ほど）。100では5行を超えると欄にスクロールバーが出た（2026-11-28 実機、ユーザー決定）
export const PROMPT_DEFAULT_HEIGHT = 160;
export const PROMPT_MIN_HEIGHT = 60;
// thumbnailの表示域も伸び縮みする欄。ノードを小さくすれば表示域も縮む
const THUMBNAIL_MIN_HEIGHT = 64;
const OPEN_BUTTON_LABEL = "🗂 Prompt Window";
const HELP_BUTTON_LABEL = "📖 Help";   // Selector・SaverのHelpボタンと同じ表示
const NODE_MIN_WIDTH = 400;

function widget(node, name) {
    return (node.widgets || []).find(w => w.name === name) || null;
}

function setValue(node, name, value) {
    const w = widget(node, name);
    if (!w) return;
    w.value = value;
    if (w.inputEl) w.inputEl.value = value;
}

// 複数行入力の見出し。文言は固定（描き方はAyaori Control Centerの箱と共通の部品）
function applyMultilineLabel(w, label) {
    return applySectionLabel(w.inputEl, label);
}

// canvas表示の複数行入力の高さ（保存した値。無い・壊れていれば既定）
export function promptHeight(node, name) {
    const value = Number(node?.properties?.[PROMPT_HEIGHTS_KEY]?.[name]);
    return Number.isFinite(value) && value >= PROMPT_MIN_HEIGHT ? value : PROMPT_DEFAULT_HEIGHT;
}

// 高さを保存する。入力欄が収まらなくなればノードを伸ばす（thumbnailが最小まで場所を譲った後の足りない分）。
// 縮めた時はノードを縮めない（空いた分はthumbnailへ入る）。使う人の操作なので、ノードの大きさの方針の対象外
// （Ayaori Settings Receiverで組を足すと伸びるのと同じ扱い）
function setPromptHeight(node, name, height) {
    if (!node.properties) node.properties = {};
    node.properties[PROMPT_HEIGHTS_KEY] = { ...(node.properties[PROMPT_HEIGHTS_KEY] || {}), [name]: height };
    const need = Number(node.computeSize?.()?.[1]);
    if (node.size && typeof node.setSize === "function" && Number.isFinite(need) && need > node.size[1]) {
        node.setSize([node.size[0], need]);
    }
    node.setDirtyCanvas?.(true, true);
}

// 入力欄の標準の伸縮。ブラウザが入力欄に書いた高さ（style.height）と、frontend が欄の高さから決めた入れ物の高さの
// 差だけ、保存する高さを変える。高さが書かれていない時（入れ物いっぱい。ノードの伸縮で入れ物が変わった時）と、
// 差が無い時は何もしない。入れ物と欄の高さの差（frontend の余白）は、その時の欄の高さと入れ物の高さから測る
function watchNativeResize(node, w, name) {
    const element = w.inputEl;
    const Observer = globalThis.ResizeObserver;
    if (!element?.style || typeof Observer !== "function" || element.ayaoriResizeWatched) return;
    element.ayaoriResizeWatched = true;
    element.style.resize = "vertical";
    new Observer(() => {
        const written = Number.parseFloat(element.style.height);
        const holder = Number.parseFloat(element.parentNode?.style?.height);
        if (!Number.isFinite(written) || !Number.isFinite(holder) || Math.round(written) === Math.round(holder)) return;
        const height = Math.max(PROMPT_MIN_HEIGHT, Math.round(promptHeight(node, name) + written - holder));
        if (height !== promptHeight(node, name)) {
            setPromptHeight(node, name, height);
            node.graph?.change?.();
        }
    }).observe(element);
}

// Random_Prompt を callback を通さずに書く（保護の処理の中から使う）
function setQuietly(node, name, value) {
    const w = widget(node, name);
    if (w) w.value = value;
    node.setDirtyCanvas?.(true, true);
}

// Random_Prompt を Off 以外にすると positive と negative を空にし、
// control_after_generate が fixed なら randomize にする（Pythonは空のwidgetだけを
// Random候補で置き換えるため。従来の挙動を保つ）
function applyRandomMode(node, mode) {
    if (mode === "Off") return;
    setValue(node, "prompt_text", "");
    setValue(node, "negative_prompt", "");
    const control = widget(node, "control_after_generate");
    if (control && control.value === "fixed") control.value = "randomize";
}

function buildThumbnail(node, doc) {
    const container = doc.createElement("div");
    container.style.position = "relative";
    container.style.width = "100%";
    container.style.height = "100%";
    container.style.boxSizing = "border-box";
    container.style.overflow = "hidden";
    container.style.display = "flex";
    container.style.justifyContent = "center";
    container.style.alignItems = "center";
    const image = doc.createElement("img");
    // 表示域の中で縦横比を保って縮める。画像の元の大きさが表示域の高さに効かないよう、
    // 表示域いっぱいに絶対配置する（Vue表示では中身の大きさでノードが伸びたため。実機で判明）
    image.style.position = "absolute";
    image.style.inset = "0";
    image.style.width = "100%";
    image.style.height = "100%";
    image.style.maxWidth = "100%";
    image.style.maxHeight = "100%";
    image.style.objectFit = "contain";
    image.style.display = "none";
    const empty = doc.createElement("span");
    empty.textContent = "No thumbnail";
    empty.style.color = "#666";
    empty.style.fontSize = "11px";
    container.appendChild(image);
    container.appendChild(empty);

    let shown = null;
    // 読めなかった画像（ファイルが無い等）は、ブラウザの壊れた画像の印でなく「No thumbnail」にする。
    // 同じ名前のままでは読み直さない（update は名前が変わった時だけ src を付ける）
    image.addEventListener("error", () => {
        image.style.display = "none";
        empty.style.display = "block";
    });
    const update = () => {
        const name = widget(node, "sample_image")?.value || "";
        if (name === shown) return;
        shown = name;
        if (name) {
            image.src = api.apiURL(`/ayaori/view_prompt_thumbnail?filename=${encodeURIComponent(name)}&t=${Date.now()}`);
            image.style.display = "block";
            empty.style.display = "none";
        } else {
            image.removeAttribute?.("src");
            image.style.display = "none";
            empty.style.display = "block";
        }
    };
    return { container, update, reset: () => { shown = null; update(); } };
}

export function installServerNode(nodeType, deps) {
    const proto = nodeType.prototype;

    const originalCreated = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = originalCreated ? originalCreated.apply(this, arguments) : undefined;
        const node = this;

        for (const name of HIDDEN_WIDGETS) {
            const w = widget(node, name);
            if (w) hideWidget(w);
        }
        // display_status は隠して値と保存を残し、共通のstatus欄に出す
        bindStatusWidget(node, widget(node, "display_status"), { doc: deps.document });
        // 実行がこのServerで止まったら、その理由をstatus欄に出す（前の保存の結果を残さない）
        showExecutionErrors(deps.api, node, (message) => {
            setValue(node, "display_status", message);
            node.setDirtyCanvas?.(true, false);
        });
        const vue = vueNodesEnabled(deps.app);
        for (const [name, minHeight] of Object.entries(MULTILINE_MIN_HEIGHT)) {
            const w = widget(node, name);
            if (!w) continue;
            if (vue) makeFlexible(w, { minHeight });
            else w.computeSize = (width) => [width, promptHeight(node, name)];
        }
        // canvas表示では出力pinの列と最初の見えるwidgetの間に余白を置く（Vue表示では置かない）
        addGapBefore(node, firstVisibleWidget(node), { app: deps.app });

        node.ayaoriGuardPending = Promise.resolve();

        // Random_Prompt: Off以外へ切り替えると positive と negative を空にするため、未保存なら
        // 先に確認する。判定の間は元の値に戻しておき、OKの後にだけ切り替える
        const random = widget(node, "Random_Prompt");
        if (random) {
            node.ayaoriRandomPrev = random.value;
            const originalCallback = random.callback;
            const applyRandom = (value, args) => {
                setQuietly(node, "Random_Prompt", value);
                node.ayaoriRandomPrev = value;
                if (originalCallback) originalCallback.apply(random, args);
                applyRandomMode(node, value);
                node.setDirtyCanvas?.(true, true);
            };
            random.callback = function (value) {
                const args = arguments;
                const previous = node.ayaoriRandomPrev ?? "Off";
                beginOperation(node);
                if (value !== "Off") {
                    setQuietly(node, "Random_Prompt", previous);
                    node.ayaoriGuardPending = (async () => {
                        const outcome = await checkBeforeOverwrite(node, FIELDS.random, deps,
                                                                   { question: randomQuestion });
                        if (outcome === "ok") applyRandom(value, args);
                    })();
                    return;
                }
                applyRandom(value, args);
                node.ayaoriGuardPending = Promise.resolve();
            };
        }

        // ボタンとthumbnail表示は保存しない。frontendはaddWidgetの引数ではなく widget の
        // serialize を見るため、widgetにも明示する（付けないとwidgets_valuesに値が混ざり、
        // workflowの読込で値が別の欄へずれる。実機で確認）
        const openButton = node.addWidget("button", OPEN_BUTTON_LABEL, null,
                                          () => deps.openWindow(node), { serialize: false });
        if (openButton) openButton.serialize = false;
        // Help は開くボタンの直後（Selectorと同じく、間に余白を置かない）
        const helpButton = node.addWidget("button", HELP_BUTTON_LABEL, null,
                                          () => deps.openHelp?.(node), { serialize: false });
        if (helpButton) helpButton.serialize = false;

        const thumbnail = buildThumbnail(node, deps.document);
        const thumbWidget = node.addDOMWidget("thumbnail", "preview", thumbnail.container,
                                              { serialize: false });
        if (thumbWidget) {
            thumbWidget.serialize = false;
            makeFlexible(thumbWidget, { minHeight: THUMBNAIL_MIN_HEIGHT });
            holdMinHeightInVue(thumbWidget, THUMBNAIL_MIN_HEIGHT, deps.app);
        }
        node.onServerStateChanged = () => thumbnail.update();
        // 窓でthumbnailを登録した時だけ、名前が同じでも読み直す（update は名前が変わった時だけ読むので、
        // 同じ名前で登録し直すとノードの上の絵が古いまま残った）
        node.onServerThumbnailReplaced = () => thumbnail.reset();
        thumbnail.update();

        // 見出しは inputEl ができてから付ける（canvas表示だけ。Vue表示では inputEl が無い）
        const labelMultiline = () => {
            let pending = false;
            for (const [name, label] of Object.entries(MULTILINE_LABELS)) {
                const w = widget(node, name);
                if (w && !applyMultilineLabel(w, label) && !w.inputEl) pending = true;
                if (w && !vue) watchNativeResize(node, w, name);
            }
            return pending;
        };
        if (labelMultiline() && typeof deps.setTimeout === "function") {
            deps.setTimeout(labelMultiline, 150);
        }

        if (node.size && node.setSize) {
            node.setSize([Math.max(node.size[0], NODE_MIN_WIDTH), node.size[1]]);
        }
        // 新しく置いた時の family は登録の一覧の先頭の名前
        takeFirstFamilyOnCreate(node, deps.app);
        return result;
    };

    // workflow読込時: Randomが有効なら従来どおりpromptを空にし、thumbnailを読み直す
    // （保存されていた値の復元なので確認しない）
    const originalConfigure = proto.onConfigure;
    proto.onConfigure = function () {
        const result = originalConfigure ? originalConfigure.apply(this, arguments) : undefined;
        this.ayaoriFamilyRestored = true;   // workflow の値を一覧の先頭で上書きしない
        const random = widget(this, "Random_Prompt");
        if (random) {
            applyRandomMode(this, random.value);
            this.ayaoriRandomPrev = random.value;
        }
        applyModelFamilyLock(this);   // workflowの読込で復元された Config の線
        this.onServerStateChanged?.();
        return result;
    };

    const originalConnections = proto.onConnectionsChange;
    proto.onConnectionsChange = function (type, slot, connected) {
        const result = originalConnections ? originalConnections.apply(this, arguments) : undefined;
        // ayaori_profile_config の接続中は model_family を無効表示にする（どの線の変化でも揃え直す）
        applyModelFamilyLock(this);
        return result;
    };

    // 実行結果は状態表示に出す。folder、名前、loaded pathは変えない
    const originalExecuted = proto.onExecuted;
    proto.onExecuted = function (message) {
        if (originalExecuted) originalExecuted.apply(this, arguments);
        const status = message && message.prompt_server_status;
        if (status && status.length > 0) {
            setValue(this, "display_status", status[0]);
            this.setDirtyCanvas?.(true, false);
        }
    };
}
