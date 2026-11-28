// APIのエラー応答の文。
// SelectorをAyaori Profile Selectorの専用fileへ移した後も、他のノードと同じ文言を使うため。
// ComfyUIのappをimportしない。

// Error text of the older (profile and preset) routes.
//
// Those routes answer with a stable `error_kind` and a fixed
// human-readable `error`. The sentence is the server's - there is deliberately
// no code-to-text table here - and `error_kind` is what identifies the failure
// for anything that wants to branch on it. `error_kind` is preferred as the
// identity, `error` is what the person reads, and the fallback covers a
// response that predates the contract.
export function apiErrorText(data) {
    if (!data) return "Unknown error";

    // `error_kind` is read first: it is what identifies the failure, and its
    // presence is what tells us the response follows the contract.
    const kind = typeof data.error_kind === "string" && data.error_kind
        ? data.error_kind
        : null;
    const sentence = typeof data.error === "string" && data.error
        ? data.error
        : null;

    if (kind) {
        // Contract response. The sentence beside the code is the server's, and
        // it is what a person should read - the code itself is never shown.
        return sentence || "Unknown error";
    }
    // No code: a response that predates the contract. Fall back to whatever
    // text it carried.
    return sentence || "Unknown error";
}
