# Gaming Gear Hub (local)

Single local launcher that puts both web configurators in one place:

- **Mouse (WLmouse Web Hub):** `/mouse/` (official WLmouse web mirror)
- **Keyboard (QMK GearHub / qmk.top v4 mirror):** `/keyboard/`
- **Testing tools (keyboard key tester):** `/keyboard/#/keyboard-testing`
- **Beast X 4K (v1) local bridge page:** `/mouse/beastx.html`

## Run

Double-click **Start Gaming Gear Hub.cmd**.

It starts a local server and opens:

- http://127.0.0.1:8787/ (hub)

Keep the console window open while using the hub. Close it to stop.

## How to use the launcher

The launcher is a single window - the mouse and keyboard settings open **inside it**,
so you do not get sent off to a separate browser tab.

- Click **Mouse settings**, **Keyboard settings**, **Testing tools** or **Beast X 4K (v1)** on the front page.
- The page loads in an embedded view with a bar at the top.
- Use the **Launcher** button (or press **Esc**) to go back to the front page.
- Use the **Mouse / Keyboard / Beast X 4K / Testing tools** switch in that top bar to change
  view without leaving the launcher and without dropping the other connection.
- **Reload** reloads the current configurator; **New window** opens it separately if you
  ever need the old behaviour.
- Deep links work too: `#/mouse`, `#/keyboard`, `#/testing`, `#/beastx` (for example
  `http://127.0.0.1:8787/#/keyboard`).

Each configurator page also keeps its own **Back to launcher** link, which returns to the
launcher front page when the page is embedded (and works as a normal link otherwise).

## How device connections work

The two configurators are **separate** and connect to devices independently:

- **WLmouse hub** uses the browser's WebHID picker (Connect Device inside the mouse page).
- **Keyboard GearHub** uses its own browser connection flow (WebHID / its own driver flow as provided by that page).
- **Beast X 4K (v1)** page uses the local Python HID bridge (/api/beastx/*) for the original Beast X 4K (VID 36A7, PID A887 dongle / A888 cable).

Because each page connects on its own, you can configure the mouse and keyboard separately.
Switching between them in the launcher keeps both embedded pages alive, so an open device
connection is not lost while the other device is being configured.

## Notes

- Use a Chromium browser (Edge/Chrome) for WebHID support.
- The hub serves your existing local mirrors in ../WLmouseWeb/site and ../qmk-top-v4; it does not modify their device protocols.
- Beast X 4K bridge requires hidapi (already used by the existing WLmouse setup).
