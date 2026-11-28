// Ayaori Universal Loaderの画面: model samplingの欄の押せる・押せない。
//
// 欄の値の出どころは sampling_source（Profile／Local）で決まる。Profileの時はprofileの値を使うので欄は押せない
// （profileに無い flux_width・flux_height だけは、FLUXか種類が分からない時に押せる）。Localの時は、上流の
// Ayaori Profile Selectorが読込時に判定したサンプリングの種類（隠し欄 sampling_detected）で使う欄だけを押せる。
// clip_skip は種類と別で、Selectorの判定がCLIPだけでない（clip_only が false）かつ外部のtext encoderを使わない
// 時だけ押せない（Selectorの判定はcheckpointに入っているCLIPしか見ないため）。
// 押せない表示だけで、欄の値は書き換えない（Profileの時にprofileの値を写すこともしない）。
//
// 決め直すのは、作った時、線をつないだ・外した時、sampling_source を切り替えた時、workflowを開いた時、
// 描画の時（上流のSelectorの判定やtext encoderの選択が変わっても、このノードには知らせが来ないため）。
// 描画の時は、決めた結果が前回と同じなら何もしない。
//
// import すると拡張を登録する（register.js から読み込む）。

import { app } from "../../../../scripts/app.js";
import { linkOf, nodeById } from "../shared/graph_links.js";

const NODE_CLASS = "AyaoriUniversalLoader";
export const SAMPLING_WIDGETS = Object.freeze([
    "sampling", "clip_skip", "zsnr", "shift", "flux_max_shift", "flux_base_shift", "flux_width", "flux_height",
]);
const FLUX_SIZE = ["flux_width", "flux_height"];
// 種類ごとに使う欄（clip_skip は種類で決めない）。unknown は全部
const USED_BY_KIND = {
    discrete: ["sampling", "zsnr"],
    flow: ["shift"],
    cascade: ["shift"],
    flux: ["flux_max_shift", "flux_base_shift", "flux_width", "flux_height"],
    other: [],
    unknown: SAMPLING_WIDGETS.filter(name => name !== "clip_skip"),
};
const KINDS = Object.keys(USED_BY_KIND);
const NONE_CHOICE = "None";

const classOf = node => node?.comfyClass || node?.type;
const widgetOf = (node, name) => (node?.widgets || []).find(w => w?.name === name);

// ayaori_profile_config の元のSelector（Rerouteは飛ばす）。見つからなければ null
function upstreamSelector(node) {
    const graph = node?.graph;
    let linkId = (node?.inputs || []).find(i => i?.name === "ayaori_profile_config")?.link;
    for (let hops = 0; linkId !== null && linkId !== undefined && hops < 32; hops++) {
        const link = linkOf(graph, linkId);
        const origin = link ? nodeById(graph, link.origin_id) : null;
        if (!origin) return null;
        if (classOf(origin) === "Reroute") {
            linkId = origin.inputs?.[0]?.link;
            continue;
        }
        return classOf(origin) === "AyaoriProfileSelector" ? origin : null;
    }
    return null;
}

// Selectorの判定。Selectorが無い、判定が空・読めない時は unknown
function detectionOf(node) {
    const selector = upstreamSelector(node);
    const unknown = { kind: "unknown", clipOnly: null, externalTe: false };
    if (!selector) return unknown;
    const te = widgetOf(selector, "text_encoder_1")?.value;
    const externalTe = typeof te === "string" && te !== "" && te !== NONE_CHOICE;
    let found = null;
    try { found = JSON.parse(String(widgetOf(selector, "sampling_detected")?.value || "")); }
    catch (_) { found = null; }
    const kind = KINDS.includes(found?.kind) ? found.kind : "unknown";
    const clipOnly = typeof found?.clip_only === "boolean" ? found.clip_only : null;
    return { kind, clipOnly, externalTe };
}

// 押せる欄の名前（SAMPLING_WIDGETS の順）
export function enabledSamplingFields(source, detection) {
    const { kind, clipOnly, externalTe } = detection;
    let enabled;
    if (source !== "Local") {
        enabled = kind === "flux" || kind === "unknown" ? FLUX_SIZE : [];
    } else {
        enabled = [...USED_BY_KIND[kind]];
        if (!(clipOnly === false && !externalTe)) enabled.push("clip_skip");
    }
    return SAMPLING_WIDGETS.filter(name => enabled.includes(name));
}

function applySamplingLocks(node) {
    if (!node || !Array.isArray(node.widgets)) return;
    const detection = detectionOf(node);
    const source = widgetOf(node, "sampling_source")?.value;
    const enabled = enabledSamplingFields(source, detection);
    let changed = false;
    for (const w of node.widgets) {
        if (!w || !SAMPLING_WIDGETS.includes(w.name)) continue;
        const locked = !enabled.includes(w.name);
        if (w.disabled === locked) continue;
        // canvas表示は widget.disabled、Vue表示は options（Ayaori Profile Managerのスイッチと同じ。Vue表示は動作保証外）
        w.disabled = locked;
        if (w.options) {
            w.options.disabled = locked;
            w.options.read_only = locked;
        }
        changed = true;
    }
    if (changed) node.graph?.setDirtyCanvas?.(true, false);
}

function safely(node) {
    try { applySamplingLocks(node); }
    catch (error) { console.warn("[Ayaori] Universal Loader sampling field update failed", error); }
}

export function installUniversalLoaderNode(nodeType) {
    const proto = nodeType.prototype;
    for (const name of ["onNodeCreated", "onConfigure", "onConnectionsChange", "onDrawForeground"]) {
        const original = proto[name];
        proto[name] = function () {
            const result = original ? original.apply(this, arguments) : undefined;
            if (name === "onNodeCreated") {
                const w = widgetOf(this, "sampling_source");
                if (w) {
                    const callback = w.callback;
                    const node = this;
                    w.callback = function () {
                        const out = callback ? callback.apply(this, arguments) : undefined;
                        safely(node);
                        return out;
                    };
                }
            }
            safely(this);
            return result;
        };
    }
}

app.registerExtension({
    name: "Ayaori.UniversalLoader",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData?.name === NODE_CLASS) installUniversalLoaderNode(nodeType);
    },
});
