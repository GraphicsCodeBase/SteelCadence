# Blender MCP servers: research notes

Would an MCP server for Blender help SteelCadence's script-driven blockout pipeline (`Tools/Blender/`)?

> Researched 2026-12-05. The official pages (blender.org/lab/mcp-server and projects.blender.org/lab/blender_mcp) sit behind a bot check and couldn't be opened, so facts about the **official** server come from secondary guides that quote it (listed at the end). Treat version numbers as "as of those guides" and confirm on blender.org before installing.

---

## 1. What exists

There are two serious options. The one you heard was "released" is the **official Blender Lab MCP server**.

| | **Official: Blender Lab MCP** | **Community: ahujasid `mcp-for-blender`** (formerly `blender-mcp`) |
|---|---|---|
| Maintainer | Blender developers (Blender Lab) | Siddharth Ahuja and contributors. Third-party; says it's not made by Blender |
| Status | Stable 1.0.0 on 27 Apr 2026, latest cited 1.0.3 (11 Sep 2026). Announced as a Claude connector 28 Apr 2026 | Very popular (~35k stars). Renamed Sep 2026. PyPI `mcp-for-blender` 2.3.1 (Nov 2026). The old `blender-mcp` 2.0.0 is a wrapper |
| Blender version | **5.1 or newer** | 3.0 or newer (Gaussian worlds need 5.3+) |
| How it runs | Add-on inside Blender on a local TCP socket (port 9876). A separate `blender-mcp` server process, launched by Claude over stdio, relays to it | Same shape: `addon.py` socket server on port 9876 plus `uvx mcp-for-blender` |
| Install | Blender extension from the Lab repository (`lab.blender.org`), or offline zip. Needs "Allow Online Access" on. Client via Claude Desktop connector, `.mcpb` bundle, or from source with `uv`. Claude Code can register it with `claude mcp add` | `uvx mcp-for-blender setup`, or `install-addon` then enable it and press Start in the N-panel |
| Tools | ~26: `execute_blender_code` (live) and `execute_blender_code_for_cli` (background Blender); `.blend` summaries (data-blocks, missing files, linked libraries, paths), each with a no-GUI twin; object summaries; **3 screenshot tools** and a thumbnail render; offline search of the **bundled Python API docs and manual**; UI `jump_to_*` helpers | ~9: `execute_blender_code`, `look` (viewport, camera, multi-angle, render), `get_scene_info`, `search_assets`/`import_asset` (Poly Haven, Sketchfab, Poly Pizza), `generate_3d` (Meshy, Tripo, Hyper3D Rodin, Hunyuan3D), `generate_gaussian_world`, `generate_image`/`generate_video`, telemetry controls |
| Outside services | None; docs are bundled, works offline | Asset sites and AI generators, several needing your own API key or a paid tier |
| Telemetry | None stated | Minimal anonymous usage record on by default (`DISABLE_TELEMETRY=true` turns it off) |
| Licence | GPL-3.0-or-later | Sources disagree: PyPI says MIT; the GitHub README says GPL-3.0 from 2.4.0 |

Both default to port **9876**, so running both at once clashes. One guide saw the first Blender answer all connections while the second showed "running" but received nothing.

**Neither has dedicated animation or rigging tools.** Both can do it only by writing `bpy` Python. The official server's docs search makes that Python more likely to be correct.

---

## 2. Security

Both servers exist to **run Python that Claude writes inside Blender**, and Blender's Python can do anything your user account can: delete files, read files, open network connections.

- **Official:** blender.org warns it runs model-written code with **no guards** against deleting data or sending it somewhere. It recommends a VM or a machine with no sensitive data. A developer-forum thread on sandboxing closed in Sep 2026 without a permission model.
- **Community:** runs any Python by default. `BLENDER_MCP_SAFE_MODE=1` pre-checks scripts and blocks file, process and network access and persistent code. The socket has **no authentication or encryption**, so keep it on localhost. Published CVEs:
  - **CVE-2026-66004** (opened via Rapid7): path traversal in `download_polyhaven_asset`. A crafted API response can write files outside the download folder (e.g. a shell startup file), which leads to persistent code execution. Medium severity (CVSS 3.1 5.3). Affects versions before commit `30a3308`.
  - **CVE-2026-10688** (unsanitised `execute_blender_code`) and **CVE-2026-10661** (injection via `input_image_url`) came up in search, but their NVD and CVE.org pages wouldn't render for me, so I couldn't confirm severity or fix status. Check them yourself.
- **Both:** anything on your machine running as you can connect to the localhost port. A **prompt injection** (text in a downloaded asset, a web page or a file Claude reads) could turn into code running in Blender. The community server's asset downloads and the generator results it pulls in widen that surface.

**What this means here:** your repo, your Unreal project and any credentials on this machine are reachable from Blender's Python. Commit before every session and keep Claude Code's per-action approval prompts on.

---

## 3. Fit with SteelCadence

### How the project works today
- Geometry comes from **checked-in scripts**, `generate_arena.py` and `generate_level.py`, following `.claude/skills/arena-blockout/SKILL.md`:
  - cm units
  - `SM_` / `UCX_` naming
  - convex hulls that never exceed the mesh silhouette
  - idempotent re-runs
  - parameters at the top of the file
- Both scripts **already export FBX** with `FBX_SCALE_UNITS`. They say to run them from Blender's Scripting tab.
- **Installed Blender is 4.5** (`C:\Program Files\Blender Foundation\Blender 4.5`). That's below the official server's 5.1 minimum.

### Something you can do today with no MCP
Claude Code can already drive Blender **headless** from the shell (`blender -b -P <script>`). That can:
- run the checked-in scripts
- export the FBX
- render a PNG from a scripted camera, which Claude can then look at

That covers most "let Claude check its own blockout" needs **without installing anything and without a socket left open**. It's the baseline to beat.

### Where an MCP would help
- **Seeing your live session.** Screenshots of the viewport *you* have open, after you've orbited to the bad spot. That's better than a headless render for "look at this corner".
- **Fixing the wall-corner seam** (the known issue in commit `a4bf2fc`). Claude can inspect vertex positions at the joint in the live scene, test a fix, look again, and then **write the fix back into `generate_level.py`**. The iteration is quicker than edit, re-run, re-render.
- **Collision-hull checks.** Querying `UCX_*` objects to confirm convexity, silhouette containment and naming against SKILL.md, as a review step.
- **Correct `bpy`.** The official server's bundled API docs reduce wrong-API mistakes, which matters since Blender 4.x to 5.x renamed things.
- **`.blend` hygiene.** Missing textures, linked libraries and paths before exporting.

### Where it would work against the project
- **Changes made live instead of in scripts.** The pipeline's whole point is that a level is *data in a versioned script*. An edit made over MCP in the live scene is lost on the next idempotent re-run and leaves no trace in git. **Rule if adopted:** MCP is for *looking and experimenting*; every kept change lands in `Tools/Blender/*.py` and the scene is regenerated.
- **The "no original art" rule.** The community server's selling points (Sketchfab, Poly Haven imports, AI-generated meshes) bring in outside or generated art. That breaks the roadmap guardrail and brings licence questions (Sketchfab licences vary). The official server has none of these, which here is a feature.
- **Scope creep.** The roadmap already flags level design beyond one arena as out of scope. Faster Blender tooling makes it easier to keep building the level kit instead of doing M1 to M3.
- **Upgrade cost.** The official server needs Blender 5.1+, so it means installing a newer Blender (it can sit beside 4.5) and checking the scripts still run on it.

### Animation
- The plan is to use **Epic's mannequin animations** (in `Content/Characters/Mannequins/Anims/`) and do the animation work in Unreal: montages, notify states, root motion, Motion Warping.
- Neither server has armature or action tools. They can touch armatures only through hand-written `bpy`.
- For M2 to M4 a Blender MCP **adds roughly nothing**. Retargeting and montage authoring happen in Unreal (IK Retargeter, Montage editor), which the Unreal plugin from Epic (Claude Code marketplace) covers better.
- The only case where it would matter is authoring custom animations in Blender. That's against the no-original-art rule, so it's out of scope.

---

## 4. Recommendation: **trial the official server later and keep it narrow. Skip the community server.**

**Skip the community one** for this project. Its strengths (asset sourcing, AI generation) are exactly what the scope rules exclude. It has published CVEs, default telemetry, and an unauthenticated socket.

**Don't adopt either yet.** The headless-Blender route already gives Claude "run the script, export, render and look". Use that first. M1 (movement) is the current milestone, not geometry.

**Trial the official server** if headless renders turn out too slow for the wall-seam and hull work. The smallest safe setup:
1. Install **Blender 5.1+ as a second, portable copy**. Leave 4.5 alone. Run the two scripts once headless on it to confirm they still work.
2. Install the **official Lab MCP extension only**. Don't install the community add-on (port clash, wider attack surface).
3. **Commit before every session.** Open only the scene the scripts generate, never other `.blend` files with work in them.
4. Register it in Claude Code at **local scope, not committed** (a project `.mcp.json` would spread it to every clone). Keep per-tool approval on and **never** use `--dangerously-skip-permissions`.
5. **Working rule:** MCP is for inspection, screenshots and experiments. Any change you keep goes into `Tools/Blender/*.py` and the scene is regenerated. Add this rule to `.claude/skills/arena-blockout/SKILL.md` when the trial starts.
6. Turn the add-on's server **off** when you're not using it. Turn "Allow Online Access" back off if nothing else needs it.

---

## Sources

**Opened and read**
- [Official Blender MCP vs community MCP for Blender (Aztech3D)](https://aztech3d.com/en/guides/blender-mcp-official-vs-community/). Side-by-side comparison, version timeline, port clash.
- [Blender MCP setup: install the official add-on and server (Aztech3D)](https://aztech3d.com/en/guides/blender-official-mcp-setup/). Step-by-step official install, Blender 5.1 requirement, Claude Code registration.
- [Blender MCP: official vs community server and setup (Voyager)](https://voyager.so/blog/blender-mcp). Official tool list from the project's own docs, licences, the sandboxing thread.
- [Blender just shipped an official MCP server (IK3D)](https://www.ik3d.fr/blender-just-shipped-an-official-mcp-server-and-at-siggraph-nvidia-read-out-the-list-of-every-dcc-that-did-the-same/). Release context, July 2026.
- [ahujasid/blender-mcp, now mcp-for-blender (GitHub)](https://github.com/ahujasid/blender-mcp). Community README: tools, install, safe mode, telemetry, licence change.
- [blender-mcp on PyPI](https://pypi.org/project/blender-mcp/). Compatibility wrapper 2.0.0 that hands off to `mcp-for-blender`.
- [CVE-2026-66004 (Rapid7)](https://www.rapid7.com/db/vulnerabilities/cve-2026-66004/). Path traversal in the community server's Poly Haven download.

**Tried but couldn't read** (bot check or JS-only page). Check these in a browser
- [blender.org/lab/mcp-server](https://www.blender.org/lab/mcp-server/). Official page and install link.
- [projects.blender.org/lab/blender_mcp](https://projects.blender.org/lab/blender_mcp). Official source repo.
- [CVE-2026-10688 (NVD)](https://nvd.nist.gov/vuln/detail/CVE-2026-10688) and [CVE-2026-10661 (NVD)](https://nvd.nist.gov/vuln/detail/CVE-2026-10661). Community server CVEs. Details unconfirmed.
