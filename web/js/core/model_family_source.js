// Ayaori Prompt Server が使う model family を、frontend で決める。
//
// backend（core/model_family.py の effective_model_family）と同じ優先順位: ayaori_profile_config が
// 接続されていれば Ayaori Profile Selector の model_family、未接続なら自ノードの model_family widget。
// 接続元は公開API node.getInputNode(slot) でたどる。接続元が Selector でなく値を読めない場合は
// null（不明）を返し、呼び出し側が保存を止める・読込で確認する。
//
// ComfyUIのappをimportしない（Nodeのtestから偽のノードへ当てるため）。通信に使う api だけをimportする。

import { api } from "../../../../scripts/api.js";

export const CONFIG_INPUT = "ayaori_profile_config";

const SELECTOR_CLASS = "AyaoriProfileSelector";
const UNKNOWN = "unknown";

function widget(node, name) {
    return (node?.widgets || []).find(w => w.name === name) || null;
}

function configSlot(node) {
    return (node?.inputs || []).findIndex(input => input && input.name === CONFIG_INPUT);
}

// backend の profile_config.normalize_classification と同じ（前後の空白を除き、空なら unknown）
export function normalizeFamily(value) {
    const text = value === null || value === undefined ? "" : String(value).trim();
    return text || UNKNOWN;
}

export function configConnected(node) {
    const slot = configSlot(node);
    if (slot < 0) return false;
    const link = node.inputs[slot].link;
    return link !== null && link !== undefined;
}

export function effectiveModelFamily(node) {
    if (!configConnected(node)) {
        const own = widget(node, "model_family");
        return own ? own.value : null;
    }
    const origin = typeof node.getInputNode === "function" ? node.getInputNode(configSlot(node)) : null;
    const isSelector = origin && (origin.comfyClass === SELECTOR_CLASS || origin.type === SELECTOR_CLASS);
    const family = isSelector ? widget(origin, "model_family") : null;
    return family ? normalizeFamily(family.value) : null;
}

// ── familyの登録 ──
//
// 名前の比べ方（NFKC、casefold）は backend の仕事。画面は名前を自分で比べず、一覧の route に値を渡して
// 当否（matches）を聞く（JS に casefold が無く、ı と i を取り違えるため）。

export const DEFAULT_DELIMITER = ", ";

// 登録の一覧と、渡した値ごとの当否。values は ウインドウが持つ model_family widget の値
export async function loadFamilies(values = []) {
    const params = new URLSearchParams();
    for (const value of values || []) {
        if (value !== null && value !== undefined) params.append("value", String(value));
    }
    const query = params.toString();
    const res = await api.fetchApi(`/ayaori/model_families${query ? `?${query}` : ""}`);
    const data = await res.json();
    if (!data || data.status !== "success") {
        const error = new Error(data?.message || data?.error_kind || "model_families_unavailable");
        error.data = data;
        throw error;
    }
    return { families: data.families || [], structures: data.structures || [], matches: data.matches || {} };
}

// 選択欄の中身。matched は backend が答えた今の名前（null は未登録、undefined は聞いていない）
export function familyChoice(families, value, { unregistered = "{value} (unregistered)", matched } = {}) {
    const names = (families || []).map(f => f.name);
    const options = names.map(name => ({ value: name, label: name }));
    const text = value === null || value === undefined ? "" : String(value);
    let selected = matched === undefined ? (names.includes(text) ? text : null) : matched;
    if (selected === null || selected === undefined || !names.includes(selected)) {
        options.push({ value: text, label: unregistered.replace("{value}", text) });
        selected = text;
    }
    return { options, selected };
}

// promptの区切り: Config がつながっていなければ ", "、接続元が Selector ならその delimiter widget、読めなければ null
export function effectiveDelimiter(node) {
    if (!configConnected(node)) return DEFAULT_DELIMITER;
    const origin = typeof node.getInputNode === "function" ? node.getInputNode(configSlot(node)) : null;
    const isSelector = origin && (origin.comfyClass === SELECTOR_CLASS || origin.type === SELECTOR_CLASS);
    const delimiter = isSelector ? widget(origin, "delimiter") : null;
    return delimiter ? String(delimiter.value ?? "") : null;
}

// 新しく置いた Server の model_family は、登録の一覧の先頭の名前。workflow の読込
// （app.configuringGraph、または読込の後の onConfigure）で作られたノードは保存された値を保つ
export function takeFirstFamilyOnCreate(node, app) {
    if (app?.configuringGraph) return Promise.resolve(false);
    return loadFamilies().then(({ families }) => {
        if (node.ayaoriFamilyRestored) return false;
        const target = widget(node, "model_family");
        const first = families[0]?.name;
        if (!target || !first) return false;
        target.value = first;
        node.setDirtyCanvas?.(true, false);
        return true;
    }).catch(() => false);
}

// 登録が変わった時に、開いている全てのウインドウの選択欄を読み直す
const familyListeners = new Set();
export function onFamiliesChanged(fn) {
    familyListeners.add(fn);
    return () => familyListeners.delete(fn);
}
export function familiesChanged(families) {
    for (const fn of [...familyListeners]) {
        try { fn(families); } catch (error) { console.warn("[Ayaori] family listener failed", error); }
    }
}

// Config 接続中は model_family widget を無効表示にする。canvas は widget.disabled、
// Vue 表示は options.read_only／options.disabled を見るため両方を揃える
export function applyModelFamilyLock(node) {
    const locked = configConnected(node);
    const family = widget(node, "model_family");
    if (family) {
        family.disabled = locked;
        family.options = family.options || {};
        family.options.read_only = locked;
        family.options.disabled = locked;
    }
    return locked;
}
