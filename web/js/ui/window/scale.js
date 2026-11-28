// ウインドウの文字の倍率。
//
// 倍率はすべてのウインドウで共通とし、ブラウザのstorageに保存する（環境ごとに画面の大きさが違うため）。
// storageは使えないことがあるので、読み書きの例外は握りつぶし、保存できなくても切り替える。
// ComfyUIのappをimportしない。

export const SCALE_VALUES = Object.freeze([75, 100, 125, 150, 175, 200]);
export const DEFAULT_SCALE = 100;
export const SCALE_STORAGE_KEY = "Ayaori.window.scale";

let current = null;
const listeners = new Set();

export function normalizeScale(value) {
    let number = null;
    if (typeof value === "number") number = value;
    else if (typeof value === "string" && /^\d+$/.test(value)) number = Number(value);
    return SCALE_VALUES.includes(number) ? number : DEFAULT_SCALE;
}

function storage() {
    try {
        return window.localStorage;
    } catch (_) {
        return null;
    }
}

export function getScale() {
    if (current === null) {
        let saved = null;
        try {
            saved = storage()?.getItem(SCALE_STORAGE_KEY) ?? null;
        } catch (_) {
            saved = null;
        }
        current = normalizeScale(saved);
    }
    return current;
}

export function setScale(value) {
    if (!SCALE_VALUES.includes(value)) return false;
    current = value;
    try {
        storage()?.setItem(SCALE_STORAGE_KEY, String(value));
    } catch (_) {
        // 保存できなくても切り替える
    }
    for (const fn of [...listeners]) {
        try { fn(value); } catch (error) { console.warn("[Ayaori] scale listener failed", error); }
    }
    return true;
}

export function subscribeScale(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
}
