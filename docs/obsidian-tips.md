# Obsidian tips

The [Daily Praxis installer](../install/README.md) creates `~/Knowledge/Personal`. Open that folder as your **vault**, the place Obsidian keeps your notes and boards. You can do this without an Obsidian account or subscription.

## Launch Obsidian

- On macOS, press **⌘ Space**, type **Obsidian**, then press **Return**. In Terminal, run `open -a Obsidian`.
- On a Linux desktop, run `~/.local/bin/obsidian` for the AppImage installed by Daily Praxis. If you already had Obsidian on your PATH, run `obsidian`.
- On a server without a display, use the vault files directly. You can skip the desktop steps.

## Open the Personal vault

If **Personal** is already open, skip to [Check privacy settings](#check-privacy-settings). If another vault opens, click its name at the bottom of the left sidebar and choose **Manage vaults**.

1. Click **Open** next to **Open folder as vault**.
2. In the folder picker, press **⇧ ⌘ G** (Shift–Command–G) on macOS or **Ctrl+L** in a Linux GTK picker.
3. Paste `~/Knowledge/Personal`, press **Return**, then click **Open**.

Look for **Boards** and **Daily** in the left sidebar. If you see the repository’s **install** and **tests** folders instead, open `~/Knowledge/Personal` before adding personal notes.

## Check privacy settings

With **Personal** open, press **⌘ ,** (Command–comma) or click the **Settings** gear at the bottom of the left sidebar. The installer leaves these settings unchanged.

| In Settings | What to do |
| --- | --- |
| **Core plugins** | Find **Sync** and **Publish**. Switch each one **off**. Leave **Canvas** enabled. |
| **Community plugins** | Keep **Restricted mode** enabled. If you see **Turn on community plugins**, you’re already in restricted mode. If restricted mode is off, click **Turn on** beside **Restricted mode** and reload if prompted. |

These settings control Obsidian’s own features. They don’t remove previously published or synced copies. If you want the vault to stay only on this machine, check that other services such as iCloud Drive or Dropbox aren’t syncing the folder.

## Start your first board

1. Close Settings. Expand **Boards** and open **example-task**. Obsidian may hide the `.canvas` extension. You should see four connected cards.
2. Right-click **example-task** in the sidebar and choose **Duplicate**. Right-click the copy and choose **Rename** to give it a task name.
3. Open the copy and double-click a card to edit it. Write your question and what you know. When you finish, update **Outcome and evidence** with your decision and why you made it.

The **Daily** folder starts empty. To record a lesson, right-click **Daily**, choose **New note**, and name it with today’s date. Type `[[` and select your board to link back to it.

[Obsidian Help on managing vaults](https://help.obsidian.md/manage-vaults) · [Settings](https://help.obsidian.md/settings) · [Plugin security](https://help.obsidian.md/plugin-security)
