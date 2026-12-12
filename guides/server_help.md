## English

Press "🗂 Prompt Window" on the node to open the window, then enter your prompt in `Prompt`. The syntax below applies to `Prompt`. Enter your negative prompt as plain text in `Negative Prompt`.

### Two ways to write

You can write `Prompt` in two ways: organize it into sections, or enter the prompt as plain text.

- Use sections to keep characters, costumes, backgrounds, and other details separate. With `prompt_input` or Ayaori List Extractor, you can replace just the sections you need.
- You can paste a prompt from another source directly into `Prompt`. You can still mark just the character and costume sections for later replacement (see "Characters and costumes in a plain-text prompt").

### Writing with sections

First write `[section]:`. Then write a section name such as `[character_1]:` and its text, and put `[/]` at the end of the section. After all the sections, put one more `[/]` to close the whole prompt.

```text
[section]:
[character_1]:
<character_1:the character>, silver hair, short hair, red eyes
[/]
[costume_1]:
black hoodie, denim shorts
[/]
[gestures]:
standing, smile, looking at viewer
[/]
[background]:
city street
[/]
[environment]:
evening
[/]
[/]
```

The first `[/]` closes the last section, and the second closes the entire prompt.

The opening tag of a section, its text and `[/]` can be on separate lines or on one line. You can also write everything from `[section]:` to the last `[/]` on one line.

```text
[section]:
[character_1]:<character_1:the character>, silver hair, short hair, red eyes[/]
[costume_1]:black hoodie, denim shorts[/]
[gestures]:standing, smile, looking at viewer[/]
[/]
```

When you save, `Prompt` is reformatted so each section's opening tag, text, and closing tag are on separate lines, as shown in the first example.

- Choose a name from "List of sections" for each section. An unlisted name prevents you from saving or running the prompt.
- Put all prompt text and LoRA tags inside sections. Text between sections or outside the outermost tags prevents you from saving or running the prompt.
- Do not put whitespace between `]` and `:`. Section names are case-insensitive (e.g. `[Character_1]:`).
- Empty sections are left out. When there are several sections with the same name, their texts are joined in the order written and become one section
- After saving, the sections in `Prompt` are in the same order as in "List of sections"

### Entering a plain-text prompt

Enter the prompt directly, without wrapping it in `[section]:` and a final `[/]`.

- Within the prompt, add `[character_N]:` for a character or `[costume_N]:` for a costume you want to replace. Close each section with `[/]` (see "Characters and costumes in a plain-text prompt").
- Marks such as `[girl]:` in a prompt from elsewhere stay as they are
- If a closing `[/]` has no matching opening tag, you cannot save or run the prompt. For example, this happens if you write `[background]: … [/]` without the outer `[section]:`.
- LoRAs can be written anywhere

### List of sections

The generation prompt follows the order shown in the table. Within `character_N` and `costume_N`, sections are sorted by number. Use numbers starting at 1, without leading zeros (so `01` is invalid). You can skip numbers.

| Section | What to write |
|---|---|
| `character_1`, `character_2`… | Character name or trigger word, character type, age, build, hair color, basic hairstyle, eye color, and natural features such as horns, ears, and tails |
| `costume_1`, `costume_2`… | Clothes worn by the character with the same number, and things they wear such as hats, glasses and hair ornaments |
| `costume` | The shared costume for characters whose costume is not given in `costume_N` |
| `gestures` | Expression, gaze, pose, action, things held in the hand, interaction between characters |
| `background` | Place, buildings, furniture, sky and ground, and things seen as objects or particles, such as raindrops and petals |
| `environment` | Time of day, season, weather, fog, atmosphere, overall color tone, art style |
| `composition` | Number of people (`1girl`, `2girls`, `solo`), positions, camera angle and distance |
| `lighting` | Light source, direction and strength of light, light color, shadows, reflections |
| `other` | Tags used by a particular model, quality tags added only to this prompt, and so on |
| `lora` | LoRAs that do not belong to a character or costume, such as art style, action or concept, and their trigger words |

If you are not sure which section to use, see the examples below. When a character or costume is replaced, what you wrote in the same section is replaced with it.

| What to write | Section |
|---|---|
| Basic hairstyle / hair blowing in the wind | `character_N` / `gestures` |
| Natural horns, ears, or tails / accessories such as costume ears | `character_N` / `costume_N` |
| Clothes, hats, glasses / things held in the hand | `costume_N` / `gestures` |
| Tags for the number of people (`1girl` etc.) | `composition` (not in `character_N`) |
| Raindrops, snow, petals / fog, haze | `background` / `environment` |
| Color of an object / color tone of the whole image | `background` / `environment` |

### Characters and costumes

- Writing `<character_1:alice>` in `character_1` makes the character's name `alice`. Use the same number for the section and `<…>`, and write only one name or trigger word inside. Write features such as hair color outside `<…>`, and tags for the number of people (such as `1girl`) in `composition`
- To refer to a character from another section, use the character's number and put a `#` at each end of the reference, as in `#character_1#`. For example, `#character_1# waving` in `gestures` becomes `alice waving` during generation
- If you omit the name or trigger word, a single character section gets `the character`. If there are several character sections, their numbers determine the names, such as `the first character` and `the second character`. After saving, you can see the automatically added names in `Prompt`.
- Write the costume of `character_1` in `costume_1`. If the character's name is `alice`, the prompt used for generation joins the name and the costume as `alice, black hoodie`. A costume name or trigger word can be given with `<costume_1:name>`
- The shared `costume` is used for characters whose costume is not given individually. A shared costume name can be given with `<costume:name>`
- If there is no `character_N` with the same number as a `costume_N`, you can save, but a warning appears. As it is, the run stops, so add a character section with the same number

### Characters and costumes in a plain-text prompt

To replace only part of a prompt, enclose that part in `[character_1]:` and `[/]` or similar. When a section with the same name comes from Ayaori List Extractor or `prompt_input`, the enclosed part is replaced.

```text
masterpiece, [character_1]:<character_1:alice>, blonde hair[/], standing in a garden
```

- When nothing replaces it, the text written in the section goes in that place. To fill it in later, you can leave an empty section such as `[character_1]:[/]`
- To replace only a costume, also put a character section with the same number as the costume. For example, write `[character_1]:alice[/], [costume_1]:black hoodie[/], in a park`
- Each section name can be used only once. A section cannot be put inside another section
- In this way of writing, `<character_N:…>` is not added automatically

### LoRA

Use `<lora:name:strength>` or `<lora:name:model strength:clip strength>` to specify a LoRA. If you give one strength, it applies to both model and clip. Use the LoRA's file name for the name; the extension is optional. For a LoRA in a subfolder, you can include the folder in the path, as in `styles/watercolor_style`.

- Write a character's LoRA in `character_N`, an individual costume's in `costume_N`, and the shared costume's in `costume`. Write LoRAs for art style, action and so on in `lora`. If you write the trigger words in the same section, they are replaced together with the LoRA when the character or costume is replaced

```text
[section]:
[character_1]:
<character_1:alice>, blonde hair, <lora:alice:1.0>
[/]
[gestures]:
standing, smile
[/]
[composition]:
1girl
[/]
[lora]:
<lora:watercolor_style:0.8>, watercolor
[/]
[/]
```

- Put `<lora:alice:1.0>` before the `[/]` that closes the section. If you put it after `[/]`, it will be outside the section, and you won't be able to save or run the prompt.
- In a plain-text prompt, you can write LoRA tags anywhere. If a LoRA tag is inside a section marked for replacement, it is replaced along with the section.
- At run time, Ayaori Prompt Server reads each `<lora:…>` and deletes it from the prompt. Trigger words stay in the prompt
- To apply the LoRAs specified in the prompt, connect Ayaori Prompt Server's `server_prompt` output to Ayaori Control Center's `server_prompt` input. If `positive_prompt` is also connected, set `Prompt Source` to `Use Server Prompt`. Then connect Ayaori Control Center's `ayaori_pipe` output to Ayaori LoRA Loader's `ayaori_pipe` input. Connect your `model` and `clip` to Ayaori LoRA Loader and use its outputs for generation. If `clip` is left disconnected, LoRA is applied only to the model.

### Mistakes and how to fix them

When writing in `Prompt` causes an error, see the table below. Errors and warnings on saving are shown in the status display of the node and the window, and the reason a run stopped is shown in the ComfyUI error. Even if you could save with a warning, the run stops if a problem remains at run time.

| What was written | On saving | How to fix |
|---|---|---|
| A name not in the list was used while writing with sections (`[charcter_1]:`, `[character_01]:`, `[character-1]:`, `[quality]:` etc.) | Cannot be saved | Change it to a name in the list |
| A space was put between `]` and `:` while writing with sections (`[character_1] :`) | Cannot be saved | Delete the space |
| The closing `[/]` for a section or for the outer `[section]:` is missing | Cannot be saved | Put `[/]` at the end of each section. When the whole prompt is enclosed in `[section]:`, put one more `[/]` at the end |
| Text was written before or after the marks that enclose the whole prompt | Cannot be saved | Move the text into a section |
| `[background]: … [/]` was written without `[section]:` | Cannot be saved | Enclose the whole prompt in `[section]:` … `[/]` |
| `[plain]:` was written | Cannot be saved | Delete `[plain]:` and the `[/]` that closes it, keeping only the text |
| A section was written inside another section, or, in a prompt not enclosed as a whole, a character or costume section with the same name was written twice | Cannot be saved | Close a section before writing the next. In a prompt not enclosed as a whole, merge sections with the same name into one |
| `<character_N:…>` has the wrong section number, appears twice in the same section, or appears outside a `character_N` section (the same rules apply to `<costume_N:…>`) | Can be saved with a warning | Write only one, with the same number, in the matching section |
| A character or costume name is empty, or contains a comma, line break, `<` or `>` | Can be saved with a warning | Write one name or trigger word inside `<…>` |
| `#character_2#` or `[costume_2]:` was written, but there is no `[character_2]:` section | Can be saved with a warning | Add `character_2`, or correct the number of the character referred to |
| All sections are empty | Can be saved with a warning | Write text in at least one section |

### prompt_input and Ayaori List Extractor

- When sections come from `prompt_input` or `ayaori_list_text` at generation, the sections with the same names in `Prompt` are replaced, including their LoRAs and trigger words. Sections with other names are used as they are. When the whole of `Prompt` is enclosed in `[section]:`, new sections can also be added
- Write sections such as `[character_1]: … [/]` in the text sent to `prompt_input` or on each line of Ayaori List. The outer `[section]:` and final `[/]` are optional. If you use them, leave no text before `[section]:` or after the final `[/]`. Text outside individual sections is not used for replacements.
- For example, writing `[character_1]:<character_1:alice>, blonde hair[/]` in a line of Ayaori List or in `prompt_input` replaces only the character. The costume and background stay as they are
- When `Prompt` is not enclosed as a whole, only the `character_N` and `costume_N` sections in the text whose names match the input can be replaced
- Replacements are used only for that generation. What `Prompt` shows and what is saved do not change
- To use Ayaori List Extractor, connect its output `ayaori_list_text` to the input with the same name on Ayaori Prompt Server. The run stops when both `prompt_input` and `ayaori_list_text` are connected, or when `list_text` of Ayaori List Extractor is connected directly to `prompt_input`

### Random_Prompt

- When `Random_Prompt` is set to anything other than `Off`, the node picks a saved prompt. The same list of candidates and the same seed produce the same pick. If `Prompt` is empty, the node uses the selected prompt. Otherwise, it uses the text already in `Prompt`.
- `All Folders` searches all save locations. `Folder layer 1`, `2` and `3` search the folder at the given level of the current save location and the folders below it. For example, when the save location is `anima/people/portrait/`, `Folder layer 2` searches `anima/people/` and below. If `Folder layer 3` finds no candidate, the range widens to the parent folder one level at a time
- Only prompts saved under the active `Model family` are eligible. If Ayaori Profile Selector is connected through `ayaori_profile_config`, the search uses the family from Ayaori Profile Selector.
- Switching to a setting other than `Off` empties `Prompt` and `Negative Prompt`. If there are unsaved changes, you are asked before switching
- If `Negative Prompt` is empty, the node uses the `Negative Prompt` from the selected saved prompt, even if you've entered text in `Prompt`.
- Use `Random_Prompt_rating` on the node to narrow the candidates. `All` does not filter by rating, `sfw` uses only prompts saved as `sfw`, and `nsfw` uses only prompts saved as `nsfw`. A saved prompt's rating is the `Content rating` value at the time you saved it
- The chosen prompt is used only for that generation, and what `Prompt` shows does not change. Empty prompts and prompts that cannot run because of mistakes in writing are not candidates. If `Prompt` is empty and there is no candidate, the run stops

### Saving and loading

- Open the window with "🗂 Prompt Window". Choose a folder on the left, select the tile of the prompt to load in the list on the right, and press "Load"
- To save, select a destination in the folder list on the left, enter a name in "Prompt name," and click "Save." This saves the current values for `Prompt`, `Negative Prompt`, `Memo`, `Model family`, and `Content rating`.
- To set a thumbnail, drag an image onto the area labeled "Drop an image here."
- When you click another tile while there are unsaved changes, the choices "Save", "Cancel" and "Don't save" appear
- Folders can be made with "New folder", up to 3 levels deep

## 日本語

ノードの「🗂 Prompt Window」を押してウインドウを開き、`Prompt` に入力します。ここで紹介する書き方は `Prompt` 用です。`Negative Prompt` にはpromptをそのまま入力します。

### 書き方は2つ

`Prompt` の書き方は2通りあります。内容ごとにセクションに分けるか、promptをそのまま入力します。

- セクションを使うと、人物・衣装・背景などを分けて書けます。`prompt_input` や Ayaori List Extractor を使えば、人物や衣装など、差し替えたいセクションだけを入れ替えられます
- 配布されているpromptなどは、そのまま `Prompt` に貼り付けて使えます。人物と衣装だけは、あとで差し替えられるようセクションに分けておくこともできます（「そのまま入力するpromptの中の人物と衣装」）

### セクションに分けて書く

まず `[section]:` を書きます。続けて `[character_1]:` などのセクション名と本文を書き、セクションの末尾に `[/]` を付けます。すべてのセクションを書いたら、最後にもう一つ `[/]` を付けて全体を閉じます。

```text
[section]:
[character_1]:
<character_1:the character>, silver hair, short hair, red eyes
[/]
[costume_1]:
black hoodie, denim shorts
[/]
[gestures]:
standing, smile, looking at viewer
[/]
[background]:
city street
[/]
[environment]:
evening
[/]
[/]
```

末尾に `[/]` が2つ続くのは、1つ目で最後のセクションを、2つ目でprompt全体を閉じるためです。

セクションの開始タグ、本文、`[/]` は、それぞれ別の行に書いても、1行にまとめてもかまいません。`[section]:` から最後の `[/]` までを1行にまとめることもできます。

```text
[section]:
[character_1]:<character_1:the character>, silver hair, short hair, red eyes[/]
[costume_1]:black hoodie, denim shorts[/]
[gestures]:standing, smile, looking at viewer[/]
[/]
```

保存すると、`Prompt` の文は最初の例のように、各セクションを改行した形に書き直されます。

- セクション名は「セクションの一覧」から選んでください。一覧にない名前を使うと、保存も実行もできません
- promptの本文と LoRA は、セクションの中に書いてください。セクションの間や全体を囲む記号の外に本文があると、保存も実行もできません
- `]` と `:` の間に空白を入れないでください。セクション名は大文字でも小文字でも使えます（例 `[Character_1]:`）
- 空のセクションは省かれます。同じ名前のセクションが複数あれば、本文を入力順につないで1つにまとめます
- 保存後の `Prompt` では、セクションが「セクションの一覧」と同じ順番で並びます

### promptをそのまま入力する

promptをそのまま使う場合は、`[section]:` と末尾の `[/]` で全体を囲まずに入力します。

- 本文の途中でも、差し替えたい人物には `[character_N]:`、衣装には `[costume_N]:` を使えます。それぞれ `[/]` で閉じてください（「そのまま入力するpromptの中の人物と衣装」）
- 配布promptにある `[girl]:` などの目印は、そのまま残ります
- 対応する開始タグがない `[/]` があると、保存も実行もできません。たとえばセクションに分けて書くときに `[section]:` を付け忘れ、`[background]: … [/]` とだけ書いた場合です
- LoRA はどこにでも書けます

### セクションの一覧

画像生成に使うpromptは、表の上から順につながります。`character_N` と `costume_N` はそれぞれ番号順です。1以上の番号を使い、`01` のように先頭に0を付けないでください。番号は飛ばしてもかまいません。

| セクション | 書くもの |
|---|---|
| `character_1`、`character_2`… | 人物名や trigger word、人物の種類、年齢、体格、髪色、基本の髪型、目の色、生えている角・耳・尻尾など |
| `costume_1`、`costume_2`… | 同じ番号の人物が着る服や、帽子・眼鏡・髪飾りなどの身に着けるもの |
| `costume` | `costume_N` で個別に衣装を指定していない人物の共通衣装 |
| `gestures` | 表情、視線、ポーズ、動作、手に持つ物、人物どうしのやり取り |
| `background` | 場所、建物、家具、空や地面、雨粒や花びらなど、物や粒として見えるもの |
| `environment` | 時刻、季節、天気、霧、空気感、全体の色合い、画風 |
| `composition` | 人数（`1girl`、`2girls`、`solo`）、立ち位置、カメラの角度・距離 |
| `lighting` | 光源、光の向きと強さ、光の色、影、反射 |
| `other` | 特定のmodelで使う tag や、このpromptだけに加えたい quality tag など |
| `lora` | 画風、動作、conceptなど、人物や衣装に属さない LoRA と、その trigger word |

どのセクションに書くか迷ったら、次の例を参考にしてください。人物や衣装を差し替えると、同じセクションに書いた内容も一緒に入れ替わります。

| 書くもの | セクション |
|---|---|
| 基本の髪型 / 風で髪がなびく | `character_N` / `gestures` |
| 生えている角・耳・尻尾 / 付け耳などの飾り | `character_N` / `costume_N` |
| 服・帽子・眼鏡 / 手に持っている物 | `costume_N` / `gestures` |
| 人数の tag（`1girl` 等） | `composition`（`character_N` には入れない） |
| 雨粒・雪・花びら / 霧・もや | `background` / `environment` |
| 物の色 / 画面全体の色合い | `background` / `environment` |

### 人物と衣装

- `character_1` に `<character_1:alice>` と書くと、その人物の名前は `alice` になります。セクションと `<…>` の番号をそろえ、中には名前か trigger word を1つだけ書いてください。髪の色などの特徴は `<…>` の外に、人数の tag（`1girl` など）は `composition` に書きます
- ほかのセクションから人物を指すときは、同じ番号の `character_1` の前後を `#` で囲み、`#character_1#` のように書きます。たとえば `gestures` に `#character_1# waving` と書くと、生成時には `alice waving` になります
- 名前や trigger word の指定を省くと、人物セクションが1つなら `the character`、複数なら番号に応じて `the first character`、`the second character` などが入ります。保存後は、補われた名前も `Prompt` で確認できます
- `costume_1` には `character_1` の衣装を書きます。人物名が `alice` なら、生成に使うpromptでは `alice, black hoodie` のように人物名と衣装がつながります。衣装の名前や trigger word は `<costume_1:名前>` で指定できます
- 個別の衣装を指定していない人物には、共通の `costume` が適用されます。共通の衣装名は `<costume:名前>` で指定できます
- `costume_N` と同じ番号の `character_N` がないと、保存はできますが警告が出ます。このままでは実行が止まるので、同じ番号の人物セクションを用意してください

### そのまま入力するpromptの中の人物と衣装

promptの一部だけを差し替えるには、その部分を `[character_1]:` と `[/]` などで囲みます。Ayaori List Extractor や `prompt_input` から同じ名前のセクションを渡せば、囲んだ部分が入れ替わります。

```text
masterpiece, [character_1]:<character_1:alice>, blonde hair[/], standing in a garden
```

- 差し替えないときは、セクションに書いた本文がその位置に入ります。中身をあとから入れるなら、`[character_1]:[/]` のように空のセクションを置いておけます
- 衣装だけを差し替えたいときも、衣装と同じ番号の人物セクションを置きます。たとえば `[character_1]:alice[/], [costume_1]:black hoodie[/], in a park` と書きます
- 同じ名前のセクションを使えるのは1回だけです。別のセクションを中に入れることもできません
- この書き方では、`<character_N:…>` は自動で追加されません

### LoRA

LoRA は `<lora:名前:強さ>` か `<lora:名前:modelの強さ:clipの強さ>` の形で書きます。強さを1つだけ指定すると、model と clip の両方に同じ値が使われます。名前には LoRA のfile名を書き、拡張子は省略できます。サブfolderにあるLoRAなら、`styles/watercolor_style` のように folder名も指定できます。

- 人物の LoRA は `character_N`、個別の衣装なら `costume_N`、共通の衣装なら `costume` に書きます。画風や動作などの LoRA は `lora` に書きます。trigger word も同じセクションに書いておくと、人物や衣装を差し替えたときに LoRA と一緒に入れ替わります

```text
[section]:
[character_1]:
<character_1:alice>, blonde hair, <lora:alice:1.0>
[/]
[gestures]:
standing, smile
[/]
[composition]:
1girl
[/]
[lora]:
<lora:watercolor_style:0.8>, watercolor
[/]
[/]
```

- セクションを閉じる `[/]` の前に `<lora:alice:1.0>` を書きます。`[/]` の後ろに書くとセクションの外に出てしまい、保存も実行もできません
- 全体を囲まないpromptでは、LoRAはどこに書いてもかまいません。差し替え用のセクションに書いた LoRA は、セクションごと入れ替わります
- Ayaori Prompt Server は実行時に `<lora:…>` を読み取り、その記述をpromptから削除します。trigger word はpromptに残ります
- promptに書いたLoRAを使うには、Ayaori Prompt Server の `server_prompt` を Ayaori Control Center の `server_prompt` につなぎます。`positive_prompt` もつないでいる場合は、`Prompt Source` で `Use Server Prompt` を選んでください。続いて Ayaori Control Center の出力 `ayaori_pipe` を Ayaori LoRA Loader の入力 `ayaori_pipe` につなぎます。LoRAを適用したい `model` と `clip` を Ayaori LoRA Loader につなぎ、このノードから出力されたものを生成に使います。`clip` をつながない場合は、modelにだけ LoRA が適用されます

### 書き方の間違いと直し方

`Prompt` の書き方でエラーが出たときは、次の表を参考にしてください。保存時のエラーや警告はノードとウインドウの状態表示で、実行が止まった理由は ComfyUI のエラーで確認できます。警告付きで保存できても、実行時に問題が残っていれば、その回の実行は止まります。

| 書き方 | 保存するとき | 直し方 |
|---|---|---|
| セクションに分けて書くときに、一覧にない名前を使った（`[charcter_1]:`、`[character_01]:`、`[character-1]:`、`[quality]:` 等） | 保存できません | 一覧にある名前に直します |
| セクションに分けて書くときに、`]` と `:` の間に空白を入れた（`[character_1] :`） | 保存できません | 空白を削除します |
| 各セクションや、全体を囲む `[section]:` を閉じる `[/]` がない | 保存できません | 各セクションの末尾に `[/]` を付けます。`[section]:` で全体を囲むときは、最後にもう一つ `[/]` を付けます |
| 全体を囲む記号の前や後ろに本文を書いた | 保存できません | 本文をセクションの中に移します |
| `[section]:` を書かずに `[background]: … [/]` と書いた | 保存できません | 全体を `[section]:` 〜 `[/]` で囲みます |
| `[plain]:` を書いた | 保存できません | `[plain]:` と、それを閉じる `[/]` を削除して、本文だけを残します |
| セクションの中に別のセクションを書いた。または、全体を囲まないpromptで、同じ名前の人物・衣装のセクションを2回書いた | 保存できません | セクションを閉じてから次のセクションを書きます。全体を囲まないpromptでは、同じ名前のセクションを1つにまとめます |
| `<character_N:…>` の番号がセクションと違う、同じセクションに2つ書いた、または `character_N` 以外に書いた（`<costume_N:…>` も同じ） | 警告付きで保存できます | 対応するセクションに、同じ番号で1つだけ書きます |
| 人物名・衣装名が空、または名前にカンマ・改行・`<`・`>` が入っている | 警告付きで保存できます | `<…>` の中には名前か trigger word を1つ書きます |
| `#character_2#` や `[costume_2]:` を書いたのに、`[character_2]:` のセクションがない | 警告付きで保存できます | `character_2` を用意するか、参照する人物の番号を直します |
| セクションをすべて空にした | 警告付きで保存できます | 少なくとも1つのセクションに本文を書きます |

### prompt_input と Ayaori List Extractor

- 生成時に `prompt_input` または `ayaori_list_text` からセクションを渡すと、`Prompt` にある同じ名前のセクションが LoRA や trigger word も含めて入れ替わります。渡した名前以外のセクションはそのまま使います。`Prompt` 全体を `[section]:` で囲んで書いた場合は、新しいセクションも追加できます
- `prompt_input` に渡すテキストや Ayaori List の各行には、`[character_1]: … [/]` の形でセクションを書きます。全体を囲む `[section]:` と最後の `[/]` は省略できます。全体を囲むときは、`[section]:` の前と最後の `[/]` の後ろに本文を書かないでください。それぞれのセクションの外に書いた本文は差し替えには使われません
- たとえば Ayaori List の1行や `prompt_input` に `[character_1]:<character_1:alice>, blonde hair[/]` と書けば、人物の指定だけが入れ替わります。衣装や背景の指定はそのままです
- `Prompt` 全体を囲まないときに差し替えられるのは、本文中の `character_N` と `costume_N` のうち、入力と名前が同じセクションだけです
- 差し替えはその回の生成にだけ使います。`Prompt` に表示される内容や保存される内容は変わりません
- Ayaori List Extractor を使う場合は、出力 `ayaori_list_text` を Ayaori Prompt Server の同じ名前の入力につなぎます。`prompt_input` と `ayaori_list_text` の両方をつないだときや、Ayaori List Extractor の `list_text` を `prompt_input` に直接つないだときは、実行が止まります

### Random_Prompt

- `Random_Prompt` を `Off` 以外にして実行すると、保存済みのpromptから1つ選びます。候補の一覧と seed が同じなら、選ばれるpromptも同じです。`Prompt` が空なら選ばれたpromptを、入力があれば入力したpromptを使います
- `All Folders` はすべての保存先から探します。`Folder layer 1`・`2`・`3` は、現在の保存先のうち、指定した階層のfolderとその下からpromptを探します。たとえば保存先が `anima/people/portrait/` なら、`Folder layer 2` で探すのは `anima/people/` とその下です。`Folder layer 3` で候補が見つからなければ、親folderへ1階層ずつ範囲を広げます
- 現在使っている `Model family` と同じ family で保存したpromptが候補になります。Ayaori Profile Selector の `ayaori_profile_config` をつないでいる場合は、Ayaori Profile Selector 側の family で探します
- `Off` 以外の設定に切り替えると、`Prompt` と `Negative Prompt` が空になります。未保存の変更があれば、切り替える前に確認が出ます
- `Negative Prompt` が空なら、選ばれたpromptの `Negative Prompt` を使います。`Prompt` に手入力した内容がある場合も同じです
- ノードの `Random_Prompt_rating` で候補を絞れます。`All` はratingで絞らず、`sfw` は `sfw` で保存したpromptだけ、`nsfw` は `nsfw` で保存したpromptだけが候補になります。保存したpromptのratingは、保存するときの `Content rating` の値です
- 選ばれたpromptはその回の生成にだけ使われ、`Prompt` の表示は変わりません。空のpromptや、書き方の間違いで実行できないpromptは候補に入りません。`Prompt` が空で候補が1つもないと、実行が止まります

### 保存と読込

- 「🗂 Prompt Window」でウインドウを開きます。左でfolderを選び、右の一覧で読み込みたいpromptのタイルを選んで「読込」を押します
- 保存するときは、左のfolder一覧で保存先を選び、「prompt名」を入力して「保存」を押します。このときの `Prompt`、`Negative Prompt`、`Memo`、`Model family`、`Content rating` が保存されます
- サムネイルに使う画像を、「ここに画像をドロップ」と表示された場所へドラッグします
- 未保存の変更がある状態で別のタイルをクリックすると、「保存」「キャンセル」「保存しない」の選択肢が表示されます
- 「新しいフォルダ」からfolderを作れます。作れるのは3階層までです

## 简体中文

按节点上的「🗂 Prompt Window」打开窗口，在`Prompt`中输入。这里介绍的写法用于`Prompt`。`Negative Prompt`中直接输入prompt即可。

### 两种写法

`Prompt`有两种写法：按内容分成section来写，或者直接输入prompt。

- 使用section，可以把人物、服装、背景等分开写。使用`prompt_input`或Ayaori List Extractor，可以只替换想替换的section，例如人物或服装
- 从其他地方找到的prompt可以直接粘贴到`Prompt`中。也可以只给人物和服装加上section标记，方便之后替换（参见「直接输入prompt时如何指定人物和服装」）。

### 分成section来写

先写`[section]:`。接着写`[character_1]:`之类的section名称和正文，每个section都用`[/]`结尾。写完所有section后，再加一个`[/]`结束整个prompt。

```text
[section]:
[character_1]:
<character_1:the character>, silver hair, short hair, red eyes
[/]
[costume_1]:
black hoodie, denim shorts
[/]
[gestures]:
standing, smile, looking at viewer
[/]
[background]:
city street
[/]
[environment]:
evening
[/]
[/]
```

末尾连续两个`[/]`，是因为第一个关闭最后的section，第二个关闭整个prompt。

section的开始标签、正文和`[/]`，可以分别写在不同的行，也可以写在一行。从`[section]:`到最后的`[/]`也可以全部写在一行。

```text
[section]:
[character_1]:<character_1:the character>, silver hair, short hair, red eyes[/]
[costume_1]:black hoodie, denim shorts[/]
[gestures]:standing, smile, looking at viewer[/]
[/]
```

保存后，`Prompt`会按第一个示例重新排版，每个section的开始标签、正文和结束标签各占一行。

- section名称请从「section一览」中选择。使用一览中没有的名称，既不能保存也不能运行
- prompt正文和LoRA标签都要写在section内。如果把正文写在两个section之间，或写在包住整个prompt的标记之外，就无法保存或运行。
- `]`和`:`之间不要加空格。section名称用大写或小写都可以（例：`[Character_1]:`）
- 空的section会被省略。有多个同名section时，会按输入顺序连接正文，合并为一个
- 保存后的`Prompt`中，section会按与「section一览」相同的顺序排列

### 直接输入prompt

直接输入prompt时，不用在开头加`[section]:`，也不用在末尾加`[/]`来框住整段内容。

- 要在正文中标出需要替换的人物或服装，可分别用`[character_N]:`和`[costume_N]:`开头，再各用一个`[/]`结尾（参见「直接输入prompt时如何指定人物和服装」）。
- 从别处获得的prompt中的`[girl]:`等标记会原样保留
- 如果某个`[/]`没有对应的开始标签，就无法保存或运行。例如，想用section写prompt，却只写了`[background]: … [/]`，没有在外层加`[section]:`。
- LoRA可以写在任何位置

### section一览

生成图像时，按表格从上到下拼接各section。`character_N`和`costume_N`各自按编号排序。编号从1开始，可以跳号，不能写成`01`这样带前导零的形式。

| section | 写入的内容 |
|---|---|
| `character_1`、`character_2`… | 人物名或trigger word、人物的种类、年龄、体型、发色、基本发型、眼睛颜色、长在身上的角・耳朵・尾巴等 |
| `costume_1`、`costume_2`… | 相同编号的人物穿的衣服，以及帽子・眼镜・发饰等穿戴的物品 |
| `costume` | 没有用`costume_N`单独指定服装的人物的共通服装 |
| `gestures` | 表情、视线、姿势、动作、手中拿的物品、人物之间的互动 |
| `background` | 场所、建筑、家具、天空和地面、雨滴和花瓣等作为物体或颗粒看到的东西 |
| `environment` | 时间、季节、天气、雾、氛围、整体色调、画风 |
| `composition` | 人数（`1girl`、`2girls`、`solo`）、站位、镜头的角度和距离 |
| `lighting` | 光源、光的方向和强度、光的颜色、阴影、反射 |
| `other` | 特定model使用的tag、只想加在这个prompt中的quality tag等 |
| `lora` | 画风、动作、concept等不属于人物或服装的LoRA，以及它们的trigger word |

不确定写在哪个section时，请参考下面的例子。替换人物或服装时，写在同一section中的内容也会一起被替换。

| 写入的内容 | section |
|---|---|
| 基本发型 / 被风吹动的头发 | `character_N` / `gestures` |
| 长在身上的角・耳朵・尾巴 / 假耳朵等饰品 | `character_N` / `costume_N` |
| 衣服・帽子・眼镜 / 手中拿的物品 | `costume_N` / `gestures` |
| 人数的tag（`1girl`等） | `composition`（不放入`character_N`） |
| 雨滴、雪花、花瓣 / 雾、薄雾 | `background` / `environment` |
| 物体的颜色 / 整个画面的色调 | `background` / `environment` |

### 人物和服装

- 在`character_1`中写`<character_1:alice>`，该人物的名字就是`alice`。section和`<…>`的编号要一致，里面只写一个名字或trigger word。发色等特征写在`<…>`之外，人数的tag（`1girl`等）写在`composition`中
- 要从其他section指代人物时，使用该人物的编号，在`character_N`前后各加一个`#`，例如`#character_1#`。在`gestures`中写`#character_1# waving`，生成时会变成`alice waving`
- 省略名字或trigger word时，如果只有一个人物section，就填入`the character`；如果有多个，则按各section的编号填入`the first character`、`the second character`等。保存后，可以在`Prompt`中看到自动填入的名字。
- 在`costume_1`中写`character_1`的服装。人物名是`alice`时，生成用的prompt中会像`alice, black hoodie`这样把人物名和服装连在一起。服装的名称或trigger word可以用`<costume_1:名称>`指定
- 没有单独指定服装的人物，会使用共通的`costume`。共通服装的名称可以用`<costume:名称>`指定
- 没有与`costume_N`相同编号的`character_N`时，可以保存，但会出现警告。这样运行会停止，请准备相同编号的人物section

### 直接输入prompt时如何指定人物和服装

要只替换prompt的一部分，用`[character_1]:`和`[/]`等包围该部分。从Ayaori List Extractor或`prompt_input`传入同名的section后，包围的部分会被替换。

```text
masterpiece, [character_1]:<character_1:alice>, blonde hair[/], standing in a garden
```

- 不替换时，写在section中的正文会放在该位置。如果之后再填入内容，可以先放一个`[character_1]:[/]`这样的空section
- 只想替换服装时，也要放一个与服装相同编号的人物section。例如写成`[character_1]:alice[/], [costume_1]:black hoodie[/], in a park`
- 同名的section只能使用一次。也不能把其他section放在section中
- 这种写法不会自动添加`<character_N:…>`

### LoRA

LoRA写成`<lora:名称:强度>`或`<lora:名称:model的强度:clip的强度>`的形式。只指定一个强度时，model和clip都使用相同的值。名称写LoRA的file名，可以省略扩展名。LoRA在子folder中时，可以像`styles/watercolor_style`这样连folder名一起指定。

- 人物的LoRA写在`character_N`，某个人物专用的服装LoRA写在`costume_N`，共用服装的LoRA写在`costume`。画风、动作等LoRA写在`lora`。把trigger word也写在同一个section里，替换人物或服装时，它就会和LoRA一起被替换。

```text
[section]:
[character_1]:
<character_1:alice>, blonde hair, <lora:alice:1.0>
[/]
[gestures]:
standing, smile
[/]
[composition]:
1girl
[/]
[lora]:
<lora:watercolor_style:0.8>, watercolor
[/]
[/]
```

- 在关闭section的`[/]`之前写`<lora:alice:1.0>`。写在`[/]`之后会跑到section之外，既不能保存也不能运行
- 在没有包围整体的prompt中，LoRA写在任何位置都可以。写在用于替换的section中的LoRA，会随section一起被替换
- Ayaori Prompt Server在运行时读取`<lora:…>`标签，并从prompt中移除该标签。trigger word会保留在prompt中。
- 要应用prompt中指定的LoRA，请将Ayaori Prompt Server的`server_prompt`输出连接到Ayaori Control Center的`server_prompt`输入。如果还连接了`positive_prompt`，请将`Prompt Source`设为`Use Server Prompt`。再将Ayaori Control Center的`ayaori_pipe`输出连接到Ayaori LoRA Loader的`ayaori_pipe`输入。把要应用LoRA的`model`和`clip`接到Ayaori LoRA Loader，生成时使用该节点的输出。不接`clip`时，LoRA只应用到model。

### 写法的错误和修改方法

`Prompt`的写法出现错误时，请参考下表。保存时的错误和警告可以在节点和窗口的状态显示中确认，运行停止的原因可以在ComfyUI的错误中确认。即使带警告保存成功，如果运行时仍有问题，该次运行也会停止。

| 写法 | 保存时 | 修改方法 |
|---|---|---|
| 分成section来写时，使用了一览中没有的名称（`[charcter_1]:`、`[character_01]:`、`[character-1]:`、`[quality]:`等） | 无法保存 | 改为一览中的名称 |
| 分成section来写时，在`]`和`:`之间加了空格（`[character_1] :`） | 无法保存 | 删除空格 |
| 某个section或外层的`[section]:`没有对应的结束标签`[/]` | 无法保存 | 在各section的末尾加上`[/]`。用`[section]:`包围整体时，最后再加一个`[/]` |
| 在包围整体的标记之前或之后写了正文 | 无法保存 | 把正文移到section中 |
| 没写`[section]:`就写了`[background]: … [/]` | 无法保存 | 用`[section]:` 〜 `[/]`包围整体 |
| 写了`[plain]:` | 无法保存 | 删除`[plain]:`和关闭它的`[/]`，只保留正文 |
| 在section中写了其他section。或者在没有包围整体的prompt中，把同名的人物・服装section写了两次 | 无法保存 | 关闭section后再写下一个section。在没有包围整体的prompt中，把同名的section合并为一个 |
| `<character_N:…>`的编号与所在section的编号不一致、在同一section中出现两次，或写在`character_N`以外的section中（`<costume_N:…>`同理） | 可以带警告保存 | 在对应的section中，用相同编号只写一个 |
| 人物名・服装名为空，或名字中含有逗号・换行・`<`・`>` | 可以带警告保存 | `<…>`中只写一个名字或trigger word |
| 写了`#character_2#`或`[costume_2]:`，却没有`[character_2]:`的section | 可以带警告保存 | 准备`character_2`，或修改所指人物的编号 |
| 所有section都为空 | 可以带警告保存 | 至少在一个section中写正文 |

### prompt_input和Ayaori List Extractor

- 生成时从`prompt_input`或`ayaori_list_text`传入section后，`Prompt`中同名的section会连同LoRA和trigger word一起被替换。传入名称以外的section照常使用。`Prompt`整体用`[section]:`包围时，也可以添加新的section
- 传给`prompt_input`的文本和Ayaori List的每一行，都按`[character_1]: … [/]`的格式写section。外层的`[section]:`和最后一个`[/]`可以省略。如果加了外层标记，`[section]:`之前和最后一个`[/]`之后都不要写正文。各section之外的正文不参与替换。
- 例如在Ayaori List的一行或`prompt_input`中写`[character_1]:<character_1:alice>, blonde hair[/]`，只有人物的指定会被替换。服装和背景的指定保持不变
- `Prompt`没有包围整体时，可以替换的只有正文中的`character_N`和`costume_N`中，与输入同名的section
- 替换只用于该次生成。`Prompt`中显示的内容和保存的内容不会改变
- 使用Ayaori List Extractor时，把输出`ayaori_list_text`连接到Ayaori Prompt Server的同名输入。同时连接`prompt_input`和`ayaori_list_text`时，或把Ayaori List Extractor的`list_text`直接连接到`prompt_input`时，运行会停止

### Random_Prompt

- 将`Random_Prompt`设为`Off`以外的选项后运行，节点会从已保存的prompt中选出一个。候选列表和seed不变时，选出的prompt也相同。`Prompt`为空时使用选出的prompt；已有内容时使用现有内容。
- `All Folders`从所有保存位置中查找。`Folder layer 1`・`2`・`3`从当前保存位置中指定层级的folder及其下面查找prompt。例如保存位置是`anima/people/portrait/`时，`Folder layer 2`查找的是`anima/people/`及其下面。`Folder layer 3`找不到候选时，会向上一级folder逐级扩大范围
- 只有保存时的family与当前`Model family`一致的prompt才会进入候选列表。如果接了Ayaori Profile Selector的`ayaori_profile_config`，就用Ayaori Profile Selector提供的family来查找。
- 切换为`Off`以外的设置时，`Prompt`和`Negative Prompt`会变为空。有未保存的修改时，切换前会出现确认
- `Negative Prompt`为空时，使用选中的prompt的`Negative Prompt`。`Prompt`中有手动输入的内容时也一样
- 可以用节点上的`Random_Prompt_rating`筛选候选。`All`不按rating筛选，`sfw`只把以`sfw`保存的prompt作为候选，`nsfw`只把以`nsfw`保存的prompt作为候选。已保存prompt的rating，是保存时`Content rating`的值
- 选中的prompt只用于该次生成，`Prompt`的显示不会改变。空的prompt，以及因写法错误而无法运行的prompt不会成为候选。`Prompt`为空且没有任何候选时，运行会停止

### 保存和加载

- 点击「🗂 Prompt Window」打开窗口。在左侧选一个folder，再从右侧列表中选中要加载的prompt卡片，点击「加载」。
- 保存时，在左侧的folder一览中选择保存位置，输入「prompt名称」并按「保存」。此时的`Prompt`、`Negative Prompt`、`Memo`、`Model family`、`Content rating`会被保存
- 把要用作缩略图的图片拖到显示「将图片拖放到这里」的位置
- 在有未保存修改的状态下点击其他图块，会显示「保存」「取消」「不保存」的选项
- 可以用「新建文件夹」创建folder，最多3层

## 繁體中文

按節點上的「🗂 Prompt Window」開啟視窗，在`Prompt`中輸入。這裡介紹的寫法用於`Prompt`。`Negative Prompt`中直接輸入prompt即可。

### 兩種寫法

`Prompt`有兩種寫法：依內容分成section來寫，或者直接輸入prompt。

- 使用section，可以把人物、服裝、背景等分開寫。使用`prompt_input`或Ayaori List Extractor，可以只替換想替換的section，例如人物或服裝
- 從其他地方取得的prompt可以直接貼到`Prompt`。也可以只替人物和服裝加上section標記，方便之後替換（請參閱「直接輸入prompt時如何指定人物和服裝」）。

### 分成section來寫

先寫`[section]:`。接著寫`[character_1]:`之類的section名稱和內文，每個section都用`[/]`結尾。寫完所有section後，再加一個`[/]`結束整個prompt。

```text
[section]:
[character_1]:
<character_1:the character>, silver hair, short hair, red eyes
[/]
[costume_1]:
black hoodie, denim shorts
[/]
[gestures]:
standing, smile, looking at viewer
[/]
[background]:
city street
[/]
[environment]:
evening
[/]
[/]
```

末尾連續兩個`[/]`，是因為第一個關閉最後的section，第二個關閉整個prompt。

section的開始標籤、內文和`[/]`，可以分別寫在不同的行，也可以寫在一行。從`[section]:`到最後的`[/]`也可以全部寫在一行。

```text
[section]:
[character_1]:<character_1:the character>, silver hair, short hair, red eyes[/]
[costume_1]:black hoodie, denim shorts[/]
[gestures]:standing, smile, looking at viewer[/]
[/]
```

儲存後，`Prompt`會依第一個範例重新排版，每個section的開始標籤、內文和結束標籤會分行顯示。

- section名稱請從「section一覽」中選擇。使用一覽中沒有的名稱，既不能儲存也不能執行
- prompt內文和LoRA標籤都要寫在section內。內文如果寫在兩個section之間，或寫在整個prompt的外層標記之外，就無法儲存或執行。
- `]`和`:`之間不要加空格。section名稱用大寫或小寫都可以（例：`[Character_1]:`）
- 空的section會被省略。有多個同名section時，會依輸入順序連接內文，合併為一個
- 儲存後的`Prompt`中，section會依與「section一覽」相同的順序排列

### 直接輸入prompt

直接輸入prompt時，不必在開頭加`[section]:`，也不必在結尾加`[/]`來框住整段內容。

- 要在內文中標出可替換的人物或服裝，可分別用`[character_N]:`和`[costume_N]:`開頭，再各用一個`[/]`結尾（請參閱「直接輸入prompt時如何指定人物和服裝」）。
- 從別處取得的prompt中的`[girl]:`等標記會原樣保留
- 如果某個`[/]`沒有對應的開始標籤，就無法儲存或執行。例如，想用section寫prompt，卻只寫了`[background]: … [/]`，沒有在外層加上`[section]:`。
- LoRA可以寫在任何位置

### section一覽

產生圖片時，依表格由上往下串接各section。`character_N`和`costume_N`各自依編號排序。編號從1開始，可以跳號，不能寫成`01`這種前面加0的形式。

| section | 寫入的內容 |
|---|---|
| `character_1`、`character_2`… | 人物名或trigger word、人物的種類、年齡、體型、髮色、基本髮型、眼睛顏色、長在身上的角・耳朵・尾巴等 |
| `costume_1`、`costume_2`… | 相同編號的人物穿的衣服，以及帽子・眼鏡・髮飾等穿戴的物品 |
| `costume` | 沒有用`costume_N`個別指定服裝的人物的共通服裝 |
| `gestures` | 表情、視線、姿勢、動作、手中拿的物品、人物之間的互動 |
| `background` | 場所、建築、家具、天空和地面、雨滴和花瓣等作為物體或顆粒看到的東西 |
| `environment` | 時間、季節、天氣、霧、氛圍、整體色調、畫風 |
| `composition` | 人數（`1girl`、`2girls`、`solo`）、站位、鏡頭的角度和距離 |
| `lighting` | 光源、光的方向和強度、光的顏色、陰影、反射 |
| `other` | 特定model使用的tag、只想加在這個prompt中的quality tag等 |
| `lora` | 畫風、動作、concept等不屬於人物或服裝的LoRA，以及它們的trigger word |

不確定寫在哪個section時，請參考下面的例子。替換人物或服裝時，寫在同一section中的內容也會一起被替換。

| 寫入的內容 | section |
|---|---|
| 基本髮型 / 被風吹動的頭髮 | `character_N` / `gestures` |
| 長在身上的角・耳朵・尾巴 / 假耳朵等飾品 | `character_N` / `costume_N` |
| 衣服・帽子・眼鏡 / 手中拿的物品 | `costume_N` / `gestures` |
| 人數的tag（`1girl`等） | `composition`（不放入`character_N`） |
| 雨滴、雪花、花瓣 / 霧、薄霧 | `background` / `environment` |
| 物體的顏色 / 整個畫面的色調 | `background` / `environment` |

### 人物和服裝

- 在`character_1`中寫`<character_1:alice>`，該人物的名字就是`alice`。section和`<…>`的編號要一致，裡面只寫一個名字或trigger word。髮色等特徵寫在`<…>`之外，人數的tag（`1girl`等）寫在`composition`中
- 要從其他section指稱人物時，使用該人物的編號，在`character_N`前後各加一個`#`，例如`#character_1#`。在`gestures`中寫`#character_1# waving`，產生時會變成`alice waving`
- 如果省略名字或trigger word，只有一個人物section時會填入`the character`；有多個人物section時，則依各section的編號填入`the first character`、`the second character`等。儲存後，可在`Prompt`中看到自動填入的名字。
- 在`costume_1`中寫`character_1`的服裝。人物名是`alice`時，產生用的prompt中會像`alice, black hoodie`這樣把人物名和服裝連在一起。服裝的名稱或trigger word可以用`<costume_1:名稱>`指定
- 沒有個別指定服裝的人物，會使用共通的`costume`。共通服裝的名稱可以用`<costume:名稱>`指定
- 沒有與`costume_N`相同編號的`character_N`時，可以儲存，但會出現警告。這樣執行會停止，請準備相同編號的人物section

### 直接輸入prompt時如何指定人物和服裝

要只替換prompt的一部分，用`[character_1]:`和`[/]`等包圍該部分。從Ayaori List Extractor或`prompt_input`傳入同名的section後，包圍的部分會被替換。

```text
masterpiece, [character_1]:<character_1:alice>, blonde hair[/], standing in a garden
```

- 不替換時，寫在section中的內文會放在該位置。如果之後再填入內容，可以先放一個`[character_1]:[/]`這樣的空section
- 只想替換服裝時，也要放一個與服裝相同編號的人物section。例如寫成`[character_1]:alice[/], [costume_1]:black hoodie[/], in a park`
- 同名的section只能使用一次。也不能把其他section放在section中
- 這種寫法不會自動加入`<character_N:…>`

### LoRA

LoRA寫成`<lora:名稱:強度>`或`<lora:名稱:model的強度:clip的強度>`的形式。只指定一個強度時，model和clip都使用相同的值。名稱寫LoRA的file名，可以省略副檔名。LoRA在子folder中時，可以像`styles/watercolor_style`這樣連folder名一起指定。

- 人物的LoRA寫在`character_N`，個別人物的服裝LoRA寫在`costume_N`，共用服裝的LoRA寫在`costume`。畫風、動作等LoRA寫在`lora`。把trigger word也寫在同一個section裡，替換人物或服裝時，它就會和LoRA一起替換。

```text
[section]:
[character_1]:
<character_1:alice>, blonde hair, <lora:alice:1.0>
[/]
[gestures]:
standing, smile
[/]
[composition]:
1girl
[/]
[lora]:
<lora:watercolor_style:0.8>, watercolor
[/]
[/]
```

- 在關閉section的`[/]`之前寫`<lora:alice:1.0>`。寫在`[/]`之後會跑到section之外，既不能儲存也不能執行
- 在沒有包圍整體的prompt中，LoRA寫在任何位置都可以。寫在用於替換的section中的LoRA，會隨section一起被替換
- Ayaori Prompt Server執行時會讀取`<lora:…>`標籤，並從prompt中移除該標籤。trigger word會留在prompt裡。
- 要套用prompt中指定的LoRA，請將Ayaori Prompt Server的`server_prompt`輸出接到Ayaori Control Center的`server_prompt`輸入。若也接了`positive_prompt`，請將`Prompt Source`設為`Use Server Prompt`。接著把Ayaori Control Center的`ayaori_pipe`輸出接到Ayaori LoRA Loader的`ayaori_pipe`輸入。將要套用LoRA的`model`和`clip`接到Ayaori LoRA Loader，產生圖片時使用此節點的輸出。未接`clip`時，LoRA只會套用到model。

### 寫法的錯誤和修改方法

`Prompt`的寫法出現錯誤時，請參考下表。儲存時的錯誤和警告可以在節點和視窗的狀態顯示中確認，執行停止的原因可以在ComfyUI的錯誤中確認。即使帶警告儲存成功，如果執行時仍有問題，該次執行也會停止。

| 寫法 | 儲存時 | 修改方法 |
|---|---|---|
| 分成section來寫時，使用了一覽中沒有的名稱（`[charcter_1]:`、`[character_01]:`、`[character-1]:`、`[quality]:`等） | 無法儲存 | 改為一覽中的名稱 |
| 分成section來寫時，在`]`和`:`之間加了空格（`[character_1] :`） | 無法儲存 | 刪除空格 |
| 某個section或外層的`[section]:`少了對應的結束標籤`[/]` | 無法儲存 | 在各section的末尾加上`[/]`。用`[section]:`包圍整體時，最後再加一個`[/]` |
| 在包圍整體的標記之前或之後寫了內文 | 無法儲存 | 把內文移到section中 |
| 沒寫`[section]:`就寫了`[background]: … [/]` | 無法儲存 | 用`[section]:` 〜 `[/]`包圍整體 |
| 寫了`[plain]:` | 無法儲存 | 刪除`[plain]:`和關閉它的`[/]`，只保留內文 |
| 在section中寫了其他section。或者在沒有包圍整體的prompt中，把同名的人物・服裝section寫了兩次 | 無法儲存 | 關閉section後再寫下一個section。在沒有包圍整體的prompt中，把同名的section合併為一個 |
| `<character_N:…>`的編號與所在section的編號不同、在同一個section寫了兩次，或寫在`character_N`以外的section（`<costume_N:…>`也一樣） | 可以帶警告儲存 | 在對應的section中，用相同編號只寫一個 |
| 人物名・服裝名為空，或名字中含有逗號・換行・`<`・`>` | 可以帶警告儲存 | `<…>`中只寫一個名字或trigger word |
| 寫了`#character_2#`或`[costume_2]:`，卻沒有`[character_2]:`的section | 可以帶警告儲存 | 準備`character_2`，或修改所指人物的編號 |
| 所有section都為空 | 可以帶警告儲存 | 至少在一個section中寫內文 |

### prompt_input和Ayaori List Extractor

- 產生時從`prompt_input`或`ayaori_list_text`傳入section後，`Prompt`中同名的section會連同LoRA和trigger word一起被替換。傳入名稱以外的section照常使用。`Prompt`整體用`[section]:`包圍時，也可以加入新的section
- 傳給`prompt_input`的文字和Ayaori List的每一行，都用`[character_1]: … [/]`的格式寫section。外層的`[section]:`和最後一個`[/]`可以省略。如果加了外層標記，就不要在`[section]:`前面或最後一個`[/]`後面寫內文。各section外的內文不會拿來替換。
- 例如在Ayaori List的一行或`prompt_input`中寫`[character_1]:<character_1:alice>, blonde hair[/]`，只有人物的指定會被替換。服裝和背景的指定保持不變
- `Prompt`沒有包圍整體時，可以替換的只有內文中的`character_N`和`costume_N`中，與輸入同名的section
- 替換只用於該次產生。`Prompt`中顯示的內容和儲存的內容不會改變
- 使用Ayaori List Extractor時，把輸出`ayaori_list_text`連接到Ayaori Prompt Server的同名輸入。同時連接`prompt_input`和`ayaori_list_text`時，或把Ayaori List Extractor的`list_text`直接連接到`prompt_input`時，執行會停止

### Random_Prompt

- 將`Random_Prompt`設為`Off`以外的選項後執行，節點會從已儲存的prompt中選出一個。候選清單和seed不變時，會選到同一個prompt。`Prompt`空白時會使用選出的prompt；已有內容時則使用原本輸入的內容。
- `All Folders`從所有儲存位置中尋找。`Folder layer 1`・`2`・`3`從目前儲存位置中指定層級的folder及其下面尋找prompt。例如儲存位置是`anima/people/portrait/`時，`Folder layer 2`尋找的是`anima/people/`及其下面。`Folder layer 3`找不到候選時，會向上一層folder逐層擴大範圍
- 只有儲存時的family與目前的`Model family`相同，prompt才會列入候選清單。若接了Ayaori Profile Selector的`ayaori_profile_config`，就依Ayaori Profile Selector提供的family搜尋。
- 切換為`Off`以外的設定時，`Prompt`和`Negative Prompt`會變為空。有未儲存的修改時，切換前會出現確認
- `Negative Prompt`為空時，使用選中的prompt的`Negative Prompt`。`Prompt`中有手動輸入的內容時也一樣
- 可以用節點上的`Random_Prompt_rating`篩選候選。`All`不依rating篩選，`sfw`只把以`sfw`儲存的prompt作為候選，`nsfw`只把以`nsfw`儲存的prompt作為候選。已儲存prompt的rating，是儲存時`Content rating`的值
- 選中的prompt只用於該次產生，`Prompt`的顯示不會改變。空的prompt，以及因寫法錯誤而無法執行的prompt不會成為候選。`Prompt`為空且沒有任何候選時，執行會停止

### 儲存和載入

- 按「🗂 Prompt Window」開啟視窗。在左側選擇folder，再從右側清單選取要載入的prompt卡片，按「載入」。
- 儲存時，在左側的folder一覽中選擇儲存位置，輸入「prompt名稱」並按「儲存」。此時的`Prompt`、`Negative Prompt`、`Memo`、`Model family`、`Content rating`會被儲存
- 把要用作縮圖的圖片拖到顯示「將圖片拖放到這裡」的位置
- 在有未儲存修改的狀態下點擊其他圖塊，會顯示「儲存」「取消」「不儲存」的選項
- 可以用「新增資料夾」建立folder，最多3層
