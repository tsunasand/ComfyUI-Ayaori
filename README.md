<!-- markdownlint-disable -->

<p align="center">
<img src="./images/title.png" width="100%" alt="Ayaori">
</p>

<p align="center">English | <a href="README.ja.md">日本語</a></p>

# ComfyUI-Ayaori

Ayaori is a set of custom nodes for ComfyUI. It saves each model's settings (loading, sampling, model sampling, image size, quality tags, LoRA) in a profile in the same folder as the model file. Select a model to load its profile and pass the settings to the connected nodes. You can also save prompts and reuse them split into named sections.

## Features

- **A profile for each model**: When you select a model, the profile saved in the same folder as the model (`<model name>_ayaprofile.json`) is loaded. If a model has no profile, Ayaori loads the first preset in the selected preset set whose name matches the model name.
- **Prompt management**: Save prompts in folders with thumbnails, and load them by choosing from the list in a window. You can also pick one of the saved prompts at random.
- **Section syntax**: Wrap the whole prompt in `[section]:` ... `[/]`, and inside it write sections such as `[background]:` ... `[/]`. Use the section names listed in the Ayaori Prompt Server Help. With Ayaori Prompt Extractor, you can send only the sections you need to nodes such as detailers.
- **Settings and prompts passed together**: Ayaori Control Center outputs the settings together in `ayaori_pipe` and the prompts together in `prompt_pipe`. Connect a Receiver node at any point to get the values.
- **LoRA in the profile too**: Write the LoRAs and trigger words you almost always use with a model in its profile, so you never forget them. Ayaori LoRA Loader applies the LoRAs written in the profile and in Ayaori Prompt Server. Use Ayaori Control Center to turn the profile's trigger words ON or OFF.
- **Saving images**: In Ayaori Image Saver you can write a file name format using the date, the model name, the seed and more. For png metadata, you can choose to use all of it (the ComfyUI workflow and prompt, and A1111-style `parameters`) or not to use it.

## Requirements

- Tested with ComfyUI 0.48.0.
- Tested in the ComfyUI **canvas** view. Compatibility with the Vue view (Nodes 2.0) is not guaranteed.
- No additional Python packages are needed. To load gguf models, a separate custom node that supports gguf is needed.
- When ComfyUI is started with `--multi-user`, profiles and presets cannot be edited, and Ayaori Prompt Server cannot pick prompts at random.

## Installation

With Git installed, run git clone in the `custom_nodes` folder of ComfyUI.

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/tsunasand/ComfyUI-Ayaori.git
```

Restart ComfyUI after installing.

## Getting started

A sample workflow is included. In **Templates** in ComfyUI, open **Ayaori_workflow_example1** under **ComfyUI-Ayaori**. The note in the workflow (**Markdown Note**) tells you which files to select again on your PC, and which extra custom node the workflow needs.

To create a profile yourself:

1. Add **Ayaori Profile Selector**, and select a model in `ckpt_name`.
2. Open the window with **Open Profile Window**, and select `model_family`.
3. If the model file contains no VAE or text encoder (such as a file with only the diffusion model), select the text encoder, `text_encoder_type` and VAE under **Loading**.
4. Press **Save**. From then on, selecting this model loads the saved settings.

For details, see the **Help** of Ayaori Profile Selector, Ayaori Prompt Server and Ayaori Image Saver. In the Ayaori Profile Selector window, hover over a setting name to see a short description.

## Nodes

| Category | Node | Summary |
|---|---|---|
| Profile | Ayaori Profile Selector | Select a model, and edit and save its profile. Passes the profile settings downstream |
| Profile | Ayaori Control Center | Takes the profile settings and the prompt, adds the quality tags and trigger words, and outputs the settings together in `ayaori_pipe` and the prompts together in `prompt_pipe`. Turns trigger words ON and OFF, and shows the connection diagram of the nodes (Connections) |
| Loader | Ayaori Universal Loader | Loads the model, text encoder and VAE using the profile's loading settings, and applies the model sampling settings |
| Loader | Ayaori LoRA Loader | Applies the LoRAs written in the profile and in Ayaori Prompt Server |
| Prompt | Ayaori Prompt Server | Saving and loading prompts, the section syntax, picking at random |
| Prompt | Ayaori Prompt Receiver | Outputs the final positive and negative prompts put together by Ayaori Control Center |
| Prompt | Ayaori Prompt Extractor | Extracts sections chosen by name, for nodes such as detailers |
| Pipe | Ayaori Settings Receiver | Outputs the selected settings from `ayaori_pipe`, such as steps, cfg or sampler |
| Image | Ayaori Size Selector | Selects the image size and batch size, and provides a latent. Uses the image sizes in the profile, or another size selected on the node |
| Image | Ayaori Scale Calc | Calculates the resolution and tile size after scaling up or down |
| Image | Ayaori Image Saver | Saves images. You can write a file name format, and choose whether to use metadata |
| Utility | Ayaori Multi Seed | Creates three seeds from one seed. For each, add an offset, subtract it, or keep the seed unchanged |
| Utility | Ayaori Text | Text in which you can write comments (`//`, `/* */`). On output, removes the comments and repeated `,`, `\|`, line breaks and spaces |
| Utility | Ayaori Text Concat | Joins up to three texts with `,`, and removes repeated `,`, `\|`, line breaks and spaces |
| Utility | Ayaori List | Write a list of items separated by `---`, each starting with `number:` |
| Utility | Ayaori List Extractor | Picks one item from a list, by its number or at random. Also provides an output for Ayaori Prompt Server |
| Utility | Ayaori Show Anything | Displays a value, and passes it through unchanged |
| Conditional | Ayaori If Value | Outputs one of two numbers as INT, FLOAT and STRING, depending on a Boolean |
| Conditional | Ayaori Compare Value | Compares a value with a number (`==`, `>` and so on) and outputs a Boolean |
| Routing | Ayaori Lazy Switch 4 / 3x3 / 2x3 | Switches inputs without running the inputs that are not used |
| Routing | Ayaori Wire Breaker | Placed in the middle of a wire. When set to Stop, you can choose not to run the next nodes (Stop Downstream), or to run them without this value (Stop Output Value). A required input with no widget still receives the original value with Stop Output Value |

## Where files are saved

| What | Where |
|---|---|
| Profiles | `<model name>_ayaprofile.json` in the same folder as the model |
| Prompts | `ComfyUI/user/<user name>/ComfyUI_Ayaori/prompts/` (usually `default`) |
| Presets, size presets and more | `ComfyUI/user/default/ComfyUI_Ayaori/` |

## Notes

- Compatibility with the Vue view (Nodes 2.0) is not guaranteed. If the display breaks right after switching between canvas and Vue, press F5 to fix it.
- Ayaori does not change the size of nodes by itself. If the contents do not fit, make the node larger.

## Help

These guides have the same contents as the Help button of the nodes.

- [Ayaori Profile Selector](guides/selector_help.md#english)
- [Ayaori Prompt Server](guides/server_help.md#english)
- [Ayaori Image Saver](guides/saver_help.md#english)

## License

[MIT](LICENSE)
