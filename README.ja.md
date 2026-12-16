<!-- markdownlint-disable -->

<p align="center">
<img src="./images/title.png" width="100%" alt="Ayaori">
</p>

<p align="center"><a href="README.md">English</a> | 日本語</p>

# ComfyUI-Ayaori

モデルごとの設定（model、TextEncoder、VAEと、sampling、model sampling、画像サイズ、quality tag、LoRA等の設定）を、モデルと同じフォルダの個別プロファイルに保存し、 モデルを選ぶと同名のプロファイルを読み込んで、その設定をワイヤで接続した各ノードへ渡すことの出来るメインノードと、プロンプトをサムネイル付きで保存することのできるプロンプト保管ノード、保存されたプロンプトの一部だけを差し替え出来るノードなど、幾つかの便利機能を備えた ComfyUI カスタムノード集です。

> [!CAUTION]
> このカスタムノードは、生成AI（Claude Code及びCodex）を使用してコードの記述を行っています。  
> 仕様設計は人間が行い、実装時には十分な監査を行っておりますが、上記をご理解いただける方のみご利用ください。

## 特徴

<p align="center">
<img src="./images/Nodes_image.png" width="100%" alt="Nodes image">
</p>

- **モデル別のプロファイル**: モデルを選ぶと、モデルと同じフォルダに保存されているプロファイル（`<モデル名>_ayaprofile.json`）を読み込みます。プロファイルの無いモデルは、選んでいるプリセット集の中から、モデル名に当てはまる最初のプリセットを読み込みます。
- **プロンプトの管理**: プロンプトをフォルダとサムネイル付きで保存し、ウインドウの一覧から選んで読み込みます。保存したプロンプトからランダムに選ぶことも出来ます。
- **セクション構文**: プロンプト全体を `[section]:` 〜 `[/]` で囲み、その中に `[background]:` 〜 `[/]` のようにセクションを分けて書いてください。セクション名は Ayaori Prompt Server の Help の一覧から選んでください。detailer などへは、Ayaori Prompt Extractor で必要なセクションだけを渡すことが出来ます。
- **設定とプロンプトをまとめて渡す**: Ayaori Control Center は、設定を `ayaori_pipe` に、プロンプトを `prompt_pipe` にまとめて出力します。値は、任意の位置で Receiver ノードを接続して取り出すことが出来ます。
- **LoRA もプロファイルに**: モデルごとにほぼ固定で使う LoRA と trigger word をプロファイルに書いておけば、間違ったモデルに使用したり、入れ忘れたりすることがありません。プロファイルと Ayaori Prompt Server に書いた LoRA は Ayaori LoRA Loader で適用し、プロファイルの trigger word は Ayaori Control Center で ON・OFF を切り替えることが出来ます。
- **画像の保存**: 標準ノードのSave imageノードの書式入力で構文が分からず悩んでいませんか？ Ayaori Image Saver は、簡単な構文で直感的に日付・モデル名・seed などを使って、保存名の書式を書くことが出来ます。png のメタデータは、全て画像内に埋め込む（ComfyUI の workflow と prompt、A1111 形式の `parameters`）か、使用しないかをスイッチ一つで切り替えることが出来ます。

## 動作環境

> [!WARNING]
> 動作保証は **canvas** 表示のみです、**Vue** 表示（Nodes 2.0）でも動作しますが、保証の対象外とさせていただきます。  
> マルチユーザー機能はサポートしません、シングルユーザーでご利用ください。

- ComfyUI 0.48.0 で動作確認済みです。
- 追加の Python パッケージは必要有りません。gguf のモデルを使用する時は、gguf に対応した別のカスタムノードが必要です。
- ComfyUI を `--multi-user` で起動している時は、プロファイルとプリセットの編集及び、Ayaori Prompt Server でプロンプトのランダムな選択は出来ません。

## インストール

ComfyUI Manager を使用してインストールしてください **（推奨）**  
ComfyUI Manager から Custom Nodes Manager を開き、Search に **ayaori** と入力してください。  
一覧に表示されたノードから、**ComfyUI-Ayaori** を探し、ノード名の右側に表示されている **Install** を押してください。  

または ComfyUI の `custom_nodes` フォルダで、git clone します（git が必要です）

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/tsunasand/ComfyUI-Ayaori.git
```

インストール後に ComfyUI を再起動してください。

## 使い始め

サンプルのワークフローが同梱されています。  
ComfyUI のテンプレートの一覧（Templates）から、ComfyUI-Ayaori の **Ayaori_workflow_example1** を開いてください。  
ワークフローの中のノート（Markdown Note）に、使う前に選び直すファイルと、必要な追加のカスタムノードを書いてあります。

自分でプロファイルを作る時の最小の手順:

1. **Ayaori Profile Selector** を置き、`ckpt_name` でモデルを選んでください。
2. **Open Profile Window** でウインドウを開き、`model_family` を選んでください。
3. ファイルに VAE や text encoder が入っていないモデル（diffusion model だけのファイルなど）は、読込の欄で text encoder、`text_encoder_type`、VAE を選んでください。
4. **Save** を押してください。以後、このモデルを選ぶと、保存した設定が読み込まれます。

詳しい説明は、Ayaori Profile Selector・Ayaori Prompt Server・Ayaori Image Saver の **Help** を確認してください。  
Ayaori Profile Selector のウインドウでは、項目名にマウスを載せると、簡単な説明が表示されます。

:beginner: canvas と Vue を切り替えた直後に表示が崩れた時は、F5 で再読み込みしてください。  
:beginner: Ayaori はノードの大きさを自動で変えません。中身が収まらない時は、ご自身でノードの大きさを調整してください。


## ノード

| カテゴリ | ノード | 概要 |
|---|---|---|
| Profile | Ayaori Profile Selector | モデルを選び、プロファイルを編集・保存する。プロファイルの設定を対応した下流のノードへ渡す |
| Profile | Ayaori Control Center | プロファイルの設定とプロンプトを受け取り、設定を `ayaori_pipe` に、quality tag と trigger word を結合したプロンプトを `prompt_pipe` にまとめて出力する。trigger word の ON・OFF と、Ayaoriノードの接続状況をモニターする接続図（Connections）を表示 |
| Loader | Ayaori Universal Loader | プロファイルの設定どおりにモデル・text encoder・VAE を読み込み、model sampling の設定を適用する。U-NETモデル・DiTモデルにプロファイルに応じて自動対応、GGUFモデル利用可能 |
| Loader | Ayaori LoRA Loader | プロファイルと Ayaori Prompt Server に書いた LoRA を適用する。Animaの層別リマップに対応 |
| Prompt | Ayaori Prompt Server | プロンプトをサムネイル付きで保存・読込する。セクション構文使用可能、プロンプトのランダム選択対応 |
| Prompt | Ayaori Prompt Receiver | Ayaori Control Center が組み立てた positive と negative のプロンプトを取り出す |
| Prompt | Ayaori Prompt Extractor | セクションを名前で選んで取り出す（detailer 用など） |
| Pipe | Ayaori Settings Receiver | `ayaori_pipe` から、選んだ項目（steps、cfg、sampler など）を取り出す |
| Image | Ayaori Size Selector | 画像サイズとバッチ数を選び、latent を作る。候補はプロファイルに設定した画像サイズから選択可能（ノードで直接別のサイズも指定・選択出来る） |
| Image | Ayaori Scale Calc | 拡大・縮小の後の解像度やタイルの大きさを計算する |
| Image | Ayaori Image Saver | 画像を保存する。保存名の書式を書くことが出来、メタデータを使用するかどうかを選択出来る |
| Utility | Ayaori Multi Seed | 1つの master seed から、足す・引く・そのままを選んで3つの seed を作る |
| Utility | Ayaori Text | コメント（`//`、`/* */`）を書くことが出来るテキストノード。出力時に、コメントと、重複した `,`・`\|`・改行・空白を取り除く |
| Utility | Ayaori Text Concat | 3つまでの入力テキストを `,` で連結し、重複した `,`・`\|`・改行・空白を取り除く |
| Utility | Ayaori List | `番号:` から `---` までを一つの組として区切られたプロンプトのリストを作成する |
| Utility | Ayaori List Extractor | Ayaori List から、指定した番号、又はランダムにプロンプトの組を1件取り出す。Ayaori Prompt Server へ渡す出力を備え、セクションを指定して Ayaori Prompt Server のプロンプトを差し替え可能 |
| Utility | Ayaori Show Anything | あらゆる値を画面に表示する。値をそのまま下流へ流す |
| Conditional | Ayaori If Value | Boolean に応じて、2つの数のどちらかを INT・FLOAT・STRING で出力する |
| Conditional | Ayaori Compare Value | 値を数と比べて（`==`、`>` など）Boolean を出力する |
| Routing | Ayaori Lazy Switch 4 / 3x3 / 2x3 | 選択されていない入力側を実行せず、入力を切り替える Lazy スイッチ |
| Routing | Ayaori Wire Breaker | ワイヤの途中に挟み、Stop の時は、先のノードを実行しないか（Stop Downstream）、その値を渡さずに実行するか（Stop Output Value）を選択出来る。ウィジェットの無い必須の入力には、Stop Output Value でも元の値が渡る |

## 保存場所

| 保存されている項目 | ファイルの場所 |
|---|---|
| プロファイル | モデルと同じフォルダの `<モデル名>_ayaprofile.json` |
| プロンプト | `ComfyUI/user/<ユーザー名>（通常は default）/ComfyUI_Ayaori/prompts/` |
| プリセット・サイズのプリセットなど | `ComfyUI/user/default/ComfyUI_Ayaori/` （ユーザーで共通）|

## バックアップ

Ayaori は保存場所以外に設定ファイルを保存しません。  
モデルと同じフォルダのプロファイルと、`ComfyUI_Ayaori` のフォルダをフォルダごとバックアップしておくことで、環境を元通り復元出来ます。  
ノードのサイズや配置はワークフローに保存されているため、設定ファイルには保存されません。  
それぞれのノードで直接設定した値や、プロファイルやプリセット等に保存されていない設定は復元されません。

## Help

ノードに内蔵された Help と同じ内容です。

- [Ayaori Profile Selector](guides/selector_help.md#日本語)
- [Ayaori Prompt Server](guides/server_help.md#日本語)
- [Ayaori Image Saver](guides/saver_help.md#日本語)

## ライセンス

[MIT](LICENSE)
