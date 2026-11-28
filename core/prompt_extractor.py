class AyaoriPromptExtractor:
    """prompt_pipe からセクション (`[名前]:` 構文) を名前指定で抽出するノード。
    Receiver を経由せず prompt_pipe を直接受け、prompt_pipe をそのまま出力するので、
    detailer の並びに沿って Extractor どうしを数珠つなぎにできる。
    section_names はカンマ区切りで複数指定可能で、指定順に delimiter で結合して出力する。
    quality_tags が Add なら、Manager が作った Tags+Emb (context_positive) を
    quality_tag_position (Prefix / Suffix) に従って結合する。抽出結果が空なら空のまま。
    negative は Manager が結合した negative 全文をそのまま出力する。
    未定義の名前を指定した場合はエラーにせず、display_status 出力で警告する (フェールソフト)。
    display_status はセクション一覧/選択結果の文字列出力で、Ayaori Show Anything 等に接続して確認する。
    ソース間の同名セクションは先行ソース (prompt_input 側) が優先 (apply_cross_source_override)。"""
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "prompt_pipe": ("PROMPT_PIPE",),
                "section_names": ("STRING", {"default": ""}),
                "quality_tags": ("BOOLEAN", {
                    "default": False, "label_on": "Add", "label_off": "None",
                    "tooltip": "Add: adds quality tags and embeddings. None: sections only."}),
            }
        }

    RETURN_TYPES = ("PROMPT_PIPE", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("prompt_pipe", "prompt", "negative", "display_status")
    FUNCTION = "extract"
    CATEGORY = "Ayaori/Prompt"

    def extract(self, prompt_pipe, section_names, quality_tags=False):
        from ..shared.text import clean_text_delimiters
        from .json_schema import canonical_section_order

        payload = prompt_pipe if isinstance(prompt_pipe, dict) else {}
        # v2 canonical section をそのまま受け取る。v1 の任意セクション名と
        # 「共通部 (name=None)」は v2 Parser の段階で unknown_section / セクション外
        # 文章として既に除去されているため、ここには届かない。
        sections = payload.get("server_sections", {}) or {}
        sep = payload.get("server_delimiter", ", ")
        join_sep = sep if sep else "\n"
        # Server の構造 error と空 prompt は Server 自身がジョブを停止するため、
        # Extractor は構造 error の状態を扱わない。

        # 選択セクション名 (カンマ区切り、大文字小文字区別なし、指定順を保持)
        selected = [n.strip().lower() for n in (section_names or "").replace('，', ',').split(',') if n.strip()]

        # prompt: 指定順にセクション本文を結合
        out_parts = []
        missing = []
        for key in selected:
            body = sections.get(key)
            if body and body.strip():
                out_parts.append(body)
            elif key in sections:
                pass
            else:
                missing.append(key)
        prompt_out = clean_text_delimiters(join_sep.join(out_parts))

        # Tags+Emb の結合。Tags+Emb の内部は Manager の delimiter で結合済みで、
        # section 本文との間は Server の delimiter でつなぐ。抽出結果が空なら
        # Tags+Emb だけを出さない (Tags+Emb は単体で使わない)。
        context = (payload.get("context_positive") or "").strip()
        if quality_tags and prompt_out and context:
            if payload.get("quality_tag_position") == "Suffix":
                prompt_out = f"{prompt_out}{join_sep}{context}"
            else:
                prompt_out = f"{context}{join_sep}{prompt_out}"

        # display_status: 定義済みセクション一覧と選択結果 (STRING 出力)
        defined = canonical_section_order(list(sections))
        lines = [f"Sections: {', '.join(defined) if defined else '(none)'}"]
        lines.append(f"Selected: {', '.join(selected) if selected else '(none)'}")
        if missing:
            lines.append(f"⚠️ Not found: {', '.join(missing)}")
        status = "\n".join(lines)

        return (prompt_pipe, prompt_out, payload.get("negative", ""), status)
