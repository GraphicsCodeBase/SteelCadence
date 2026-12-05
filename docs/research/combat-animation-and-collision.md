# Combat animation and hit detection: research notes

How melee hits are detected and resolved in an action game, with a recommended approach for SteelCadence's deflect-driven boss fight (roadmap M2 animation, M3 combat core, M4 boss AI).

> Sources are listed at the end. Anything marked *suggestion* is my own reasoning or a starting value to tune, not something a source states.

---

## 0. What the template already does

`Source/SteelCadence/Variant_Combat/` is Epic's combat reference. Its hit detection works like this:

- `UAnimNotify_DoAttackTrace` is a single-frame **notify**, not a notify *state*. It calls `ICombatAttacker::DoAttackTrace(BoneName)` on the owner.
- `ACombatCharacter::DoAttackTrace` (`CombatCharacter.cpp:255`) runs **one** `SweepMultiByObjectType`:
  - It starts at the bone's socket and ends at `MeleeTraceDistance` along the **actor's forward vector**.
  - It uses a sphere of `MeleeTraceRadius` and queries `ECC_Pawn` and `ECC_WorldDynamic`.
- Each hit that implements `ICombatDamageable` gets `ApplyDamage(...)` plus an impulse. There is no guard, deflect or invulnerability check in between.
- `NotifyEnemiesOfIncomingAttack` sweeps a wider sphere and calls `NotifyDanger` on targets. That gives AI a warning before the hit lands, which is useful for a boss that reacts to the player.
- Combos use montage sections and `AnimNotify_CheckCombo`. An input buffer stores the press time (`CachedAttackInputTime`) and accepts it within a tolerance.

**What that means:** the template checks one instant per attack, in a straight line along the actor's forward vector. It ignores the weapon's real arc, and it has no window, no per-swing hit list and no defence step. It works for template enemies, but it can't support deflect timing, because nothing between "sword touched you" and "you take damage" asks what state the defender is in. Keep the *shape* (notify, then attacker interface, then damageable interface) and replace the trace and the resolution step.

---

## 1. Hit detection approaches

| Approach | How it works | Good for | Weak spots |
|---|---|---|---|
| **One-shot notify trace** (the template) | One sweep at a single animation frame | Simple attacks, prototypes | Misses arcs. Hits depend on which frame you picked. The hit can feel disconnected from the blade |
| **Notify-state socket sweep** | `NotifyBegin` stores the weapon sockets' positions. Each `NotifyTick` sweeps from the previous to the current position, and `NotifyEnd` clears state | Swords and any swing. The standard approach | Must handle low frame rates and fast rotation (see below) |
| **Weapon collider overlap** | A collision component on the weapon is enabled during the window, then you listen for overlaps | Easy to set up. Epic's **Parrot** sample toggles weapon hitboxes with begin/end notifies | Overlaps are only checked at positions per frame, so fast blades tunnel through. Ordering is less precise |
| **Per-bone hitbox vs hurtbox shapes** | Attack shapes and body shapes are authored per bone, like fighting games | Big bosses (claws, tails, body slams) | More authoring work. You need your own channel so movement collision isn't affected |
| **Physics-asset hurtboxes** | The skeletal mesh's physics asset bodies (capsules per bone) act as what gets hit | Large or oddly shaped bosses without hand-authoring shapes | Physics asset shapes are built for ragdoll, not gameplay. Tune them or use a separate asset |

### Fast swings that skip past targets between frames
This is the main problem with notify-state sweeps. Community threads and the **MeleeTrace** plugin all point to the same fixes:

1. **Sweep from the last position to the current one**, never just "where is the sword now". MeleeTrace sweeps spheres between the socket's previous and current positions.
2. **Substep when the weapon rotates a lot.** A straight segment between two frames cuts the corner of an arc. Split the frame into N sub-sweeps, interpolating socket positions, with N based on the rotation angle since last tick. Forum advice suggests a minimum angle per substep.
3. **Sweep along the blade, not one point.** Trace multiple points (hilt, middle, tip), or sweep a capsule that covers the blade.
4. Notify ticks depend on frame rate. Threads report notify-state traces giving different results at different frame rates, and notifies getting unreliable below 60 fps. Interpolating in step 2 is what hides this.

### Stopping the same swing from hitting twice
- Keep a `TSet<TWeakObjectPtr<AActor>> HitThisSwing` that is **cleared on `NotifyBegin`** and checked before damage. This is required because the sweep runs every tick.
- Key the set by **actor**, not component. A boss with several hurtboxes would otherwise take one hit per body part per swing. *Suggestion:* store the first hurtbox component hit, if you want hit-zone bonuses.
- Multi-hit attacks (a flurry of slashes) use **several separate windows**. Each window clears the set, rather than one long window.

---

## 2. Boss-specific collision problems

**Two collision systems, kept separate.** *Suggestion, and standard practice:*
- **Movement collision** is the CMC capsule, on channel `Pawn`. Keep it small and honest.
- **Hit collision** is hurtbox shapes on a custom object channel, e.g. `ECC_GameTraceChannel1 = Hurtbox`. Weapon sweeps query **only** that channel.

The template's `ECC_Pawn` query means the capsule *is* the hurtbox. That's fine for the player, but wrong for a boss with arms and a weapon that stick out past its capsule.

**Large or multi-part hurtboxes.**
- Attach a few primitives (capsules on torso, head, arms) to bones, or use selected physics asset bodies.
- The Parrot sample disables the boss's hurtbox during a "rage" sequence to make it invulnerable. That's the simplest i-frame trick.

**Capsule vs capsule pushing.** Pawn-on-pawn blocking lets the boss's capsule shove the player during root motion attacks. Choose per attack:
- **Should push** (body slams, shoulder charges): keep blocking. Optionally apply a knockback on contact so it reads as intended.
- **Shouldn't push** (sword swings that drift forward): stop the root motion short of the player instead. Motion Warping can offset the target ("land 150 cm in front of the player"). Or temporarily set the boss capsule's `Pawn` response to `Overlap` inside a notify state and restore it after.

**Turning and tracking during an attack.** This is what makes a boss feel fair or cheap. *Suggestion:*
- Use a `Tracking` notify state over the **wind-up only**, during which the boss rotates toward the player with a capped turn rate.
- Lock rotation during active frames, so a well-timed sidestep works.
- Delayed or "rolled" attacks, where tracking stays on late, are deliberate design choices.
- Motion Warping does the same job for translation: the warp window should end at the moment of strike, per Epic's docs.

**Keeping the player out of the boss.**
- Don't scale up the boss capsule to cover its body. That makes invisible walls. Keep the capsule tight and use hurtboxes for hits.
- Make root motion stop short of the player, as above.
- *Suggestion:* add a short "separation" push in the boss tick that nudges the player out if their capsules overlap after a warp.

**Small, enclosed arena (the Ashen Court).** The concept sheet's 24 m floor with 6 m walls helps the fight design and causes collision edge cases:
- Players get **pinned against walls** by pushing attacks. Clamp warp targets so the boss never warps the player into geometry, and limit knockback near walls.
- The concept sheet's invisible blocking volume should block `Pawn` and **camera** traces, but not `Hurtbox` sweeps.
- Pillars block sightlines and weapon sweeps. Decide whether a sword hitting a pillar should "clang" and end the swing. *Suggestion:* yes for player attacks, since it reads as weight. Maybe no for the boss, so pillar-hiding doesn't trivialise the fight. That matches the sheet's own point that the fight should be about reading the boss, not managing the floor.

---

## 3. Turning a hit into a result: deflect, posture, i-frames, hit-stop

The key change from the template is that **a hit is a request, not damage**. The sweep reports "weapon W from attacker A touched defender D at point P during attack X". A resolver then decides what happened.

**Suggested resolution order** (Sekiro-style, built from the deflect, guard and perilous rules in the SUPERJUMP and God of War sources):
1. **Invulnerable?** (i-frames, a deathblow animation, a scripted phase change): ignore the hit.
2. **Perilous attack?** Check the attack's tag (`Attack.Perilous.Thrust`, `.Sweep`, `.Grab`). These can't be guarded; each has a specific counter (sidestep, jump, Mikiri-style).
3. **In the deflect window?** Deal **posture damage to the attacker**, a small posture hit to the defender, and play the deflect effects. This is the core verb.
4. **Guarding?** Damage the defender's posture, and possibly reduce health damage.
5. **Otherwise:** take health damage, a hit reaction and some posture damage.
6. **Posture full?** Posture break. Open a deathblow window by tagging `State.PostureBroken` for N seconds.

SUPERJUMP notes that in Sekiro, **a missed deflect falls back to a guard**, and the window is generous. That's why the deflect is "block pressed recently" and not a separate button.

**How to put deflect timing in code.** *Suggestion:* use a **timestamp**, not an animation window. Record `LastBlockPressedTime` on press. When a hit resolves, the defender deflected if `HitTime - LastBlockPressedTime <= DeflectWindow`, still guarding and facing the attacker.
- This doesn't depend on frame rate and is easy to show in a debug HUD.
- Starting value to tune: **about 0.15–0.2 s**, then add anti-spam (each extra press within ~0.5 s shrinks the next window). This number is my suggestion; the sources don't give Sekiro's exact frame counts.

**GAS wiring** (for M3, when the GAS plugin gets enabled):
- The attacker's ability runs the weapon window. On a hit, it sends a **Gameplay Event** (`Event.Melee.Hit`) with the defender and hit result to the defender's ASC.
- A passive "HitResolver" ability on the defender, triggered by that event, runs the order above. It reads **gameplay tags** (`State.Deflecting`, `State.Guarding`, `State.Invulnerable`) and applies **Gameplay Effects** (health damage, posture damage) to the right target.
- Notify states that grant and remove tags for the window are how the animation drives the rules: `ANS_Invulnerable`, `ANS_SuperArmor`, `ANS_PerilousWindup`, `ANS_CancelWindow`.
- Tranek's GASDocumentation is the standard community reference for events, tags and effects. Epic's own GAS page is high-level only.

**Hit-stop and hit reactions.**
- **Hit-stop:** God of War (2018) snaps the target to its hit pose and **holds both characters on that first frame briefly**. UhiyamaLab's UE5 article does it with **per-actor `CustomTimeDilation`** (about 0.05 for about 0.07 s), not global time dilation. It stores the original value and guards re-entry so a second hit doesn't overwrite it.
  - *Suggestion:* scale the duration by result. Deflect gets the longest and crispest, a normal hit is medium, a guard is short. A perfect deflect is the "reward" beat.
- **Only fire feedback after resolution.** UhiyamaLab specifically says to move effects to after damage actually lands when enemies can guard or be invulnerable. That's exactly the bug the template has.
- **Camera shake:** the God of War developers say they *reduced* camera shake and relied on sound and large animation arcs for impact. Use it sparingly.
- **Boss reactions:** God of War's first boss reacts to every hit but sometimes counterattacks or dashes away, which prevents infinite combos. That's the same idea as "punishes spam" in the M4 goals.

---

## 4. The animation side

**Montages** hold every attack, deflect, hit reaction and deathblow.
- Sequences in the same slot override each other, so plan your slots: e.g. `FullBody` for attacks and deflects, `UpperBody` for guard-hold overlays.
- Sections let you jump between combo steps, as the template does with `Montage_JumpToSection`.

**Notify states** are where gameplay timing lives. Begin, Tick and End fire on entering, staying in and leaving the range. A typical attack montage carries:
- `Tracking` (wind-up): boss or player rotates toward the target.
- `MotionWarp` (wind-up into the strike): closes distance. It must end at the moment of strike.
- `HitWindow` (active frames): the weapon sweep.
- `PerilousTell` (just before active): the visual and audio cue plus the tag.
- `CancelWindow` / `ComboWindow` (recovery): when buffered input may take over.
- `Invulnerable` / `SuperArmor` where needed.

There are known forum issues with notify states ending early or being skipped during montage repositioning or root motion. The template's `AttackMontageEnded` cleanup pattern is the backstop: always clear the window state when the montage ends or is interrupted.

**Startup, active and recovery.**
- **Startup** (anticipation) is the readable tell; for a boss, this is what the player learns.
- **Active** frames are the `HitWindow` notify state.
- **Recovery** is the punish window and where cancels sit.

Animators author the motion. Designers then place the notify-state boundaries on it and tune by moving them, not by re-animating. *Suggestion:* author at 30 fps, view in frames, and log frame data to a table so `docs/combat-system.md` (M6) can explain "why those frame counts".

**Root motion.**
- Attacks and lunges should use root motion so feet don't slide. Set **Enable Root Motion** on the asset and use **Root Motion from Montages Only** in the Anim Blueprint.
- That mode moves anim graph update to the game thread, which costs performance. That's fine for two characters.
- While Walking or Falling, root motion's Z is ignored and gravity applies.

**Motion Warping.**
- It changes root motion at runtime to reach a target.
- Enable the plugin and add `UMotionWarpingComponent` to the character. Put a Motion Warping notify state (Skew Warp) in the montage, and set the target from code with `AddOrUpdateWarpTarget...`, using a name that matches.
- This is how the boss lunges the right distance and how a deathblow snaps the player into position.

**Locomotion: blendspaces and anim layers.**
- A blendspace (speed and direction) drives walk, jog and strafe. Lock-on combat wants **strafing locomotion** (direction relative to the target).
- Linked anim layers let the boss's phase 2 swap its locomotion or idle set without rewriting the graph. That's a cheap way to show the M4 phase change.

---

## 5. Recommended approach for SteelCadence

1. **Keep the template's interfaces, replace the trace.**
   - Add `UAnimNotifyState_MeleeWindow` (sockets `WeaponBase`/`WeaponTip`, radius, attack tag).
   - Sweep previous to current per tick, with angle-based substeps and a per-swing `HitThisSwing` set.
   - **Why:** it fixes tunneling and double hits, and it's the industry-standard shape. You could also drop in **MeleeTrace** (MIT), but writing it yourself is the more valuable portfolio piece.
2. **Add a `Hurtbox` collision channel.** Weapon sweeps query only it. The player uses one capsule hurtbox; the boss uses 3–5 bone-attached capsules. **Why:** it separates "can I walk here" from "did that hit".
3. **Put a resolver between hit and damage** (the six-step order in section 3), driven by gameplay tags. **Why:** this is the deflect system. Everything Sekiro-like (posture, perilous, deathblow) lives here, and it's testable without animation.
4. **Deflect is a timestamp window, not a notify.** Add anti-spam decay. **Why:** it doesn't depend on frame rate, it can be debugged, and it matches "missed deflect means guard".
5. **Boss attacks:**
   - Wind-up uses `Tracking` and `MotionWarp` (stopping short of the player); active frames lock rotation; recovery is the punish window.
   - Pushing attacks are opted in per attack.
   - **Why:** fair, readable attacks, and no player clipping in a small arena.
6. **Hit-stop with per-actor time dilation**, scaled by result (deflect > hit > guard), fired after resolution. Keep camera shake light.
7. **Order of work across milestones:**
   - M2: the notify-state vocabulary, montages and root motion.
   - M3: GAS attributes, resolver and deflect.
   - M4: boss tracking and warp tuning, and phase 2 via anim layers.
   - The template's `NotifyDanger` hook is a ready-made input for boss AI that reacts to player attacks.

---

## 6. Resources

### Checked: the page loaded and was read
| Resource | Why it's worth it |
|---|---|
| [Motion Warping in Unreal Engine (Epic)](https://dev.epicgames.com/documentation/en-us/unreal-engine/motion-warping-in-unreal-engine) | Official setup for warp windows. Warp windows end at the strike, Skew Warp, target-name matching |
| [Root Motion in Unreal Engine (Epic)](https://dev.epicgames.com/documentation/en-us/unreal-engine/root-motion-in-unreal-engine) | Root motion modes, the game-thread cost, gravity overriding root motion Z |
| [Animation Montage in Unreal Engine (Epic)](https://dev.epicgames.com/documentation/en-us/unreal-engine/animation-montage-in-unreal-engine) | Slots, sections, child montages. The base for every attack asset |
| [Combat in Parrot (Epic sample)](https://dev.epicgames.com/documentation/unreal-engine/combat-in-parrot-for-unreal-engine?lang=en-US) | A shipped Epic sample using notify-toggled weapon hitboxes and body hurtboxes, plus boss invulnerability by disabling its hurtbox |
| [Gameplay Ability System (Epic)](https://dev.epicgames.com/documentation/en-us/unreal-engine/gameplay-ability-system-for-unreal-engine) | Official entry point. High-level only, so follow its sub-pages for tags, events and effects |
| [Lyra Sample Game (Epic)](https://dev.epicgames.com/documentation/en-us/unreal-engine/lyra-sample-game-in-unreal-engine) | A real project structure built on GAS. Shooter-focused with no melee, so read it for GAS architecture |
| [tranek/GASDocumentation (GitHub)](https://github.com/tranek/GASDocumentation) | The community GAS reference. Explains events, tags and effects far better than the official docs. Last updated around 2024, so check it against 5.7 |
| [rlewicki/MeleeTrace (GitHub)](https://github.com/rlewicki/MeleeTrace) | An MIT plugin doing previous-to-current socket sphere sweeps from a notify state. Use it as a reference implementation or drop it in |
| [The Art and Science of Sekiro's Combat (SUPERJUMP)](https://www.superjumpmagazine.com/the-art-and-science-of-sekiros-combat/) | Design reading on deflect versus guard, generous windows, telegraphed moves with specific counters |
| [Behind the scenes of God of War's first boss battle (PlayStation Blog)](https://blog.playstation.com/2018/08/16/fighting-a-god-behind-the-scenes-of-god-of-wars-first-boss-battle/) | How each boss attack teaches a defence, and how the boss avoids infinite combos |
| [What makes God of War (2018)'s combat tick (PlayStation Blog)](https://blog.playstation.com/?p=370399) | Developers on hit-stop (hold both characters on the hit pose frame), less camera shake, and unblockable-attack tells |
| [Building hit feel in UE5: hitstop, shake, knockback (UhiyamaLab)](https://uhiyama-lab.com/en/notes/ue/game-feel-hit-feedback/) | A practical UE5 recipe: per-actor time dilation for hitstop, re-entry guard, fire effects only after damage lands. Its author says the code wasn't tested on hardware |
| [Master of the Katana: Melee Combat in Ghost of Tsushima (GDC Vault)](https://gdcvault.com/play/1027019/Master-of-the-Katana-Melee) | Members-only video; only the overview is public. Worth it if you have Vault access, as the closest shipped game to SteelCadence's fantasy |

### Found in search but couldn't be opened (HTTP 403 to automated fetch). Open these in a browser
- [Anatomy of an Enemy Attack in Dark Souls 3 (Game Developer)](https://www.gamedeveloper.com/game-platforms/anatomy-of-an-enemy-attack-in-dark-souls-3). Search snippets say it breaks attacks into anticipation, attack and recovery.
- [How Naughty Dog defined melee in The Last of Us Part II (Game Developer)](https://gamedeveloper.com/design/how-naughty-dog-defined-melee-attacks-and-behaviors-in-i-the-last-of-us-part-ii-i-). Covers the GDC 2021 talk; snippets mention timeline events for hit frames and target tracking.
- [Crash Course in Animation Notifies (Unreal Engine blog, 2014)](https://www.unrealengine.com/en-US/blog/crash-course-in-animation-notifies). Old but clear on notify state Begin, Tick and End.
- [Designing great hitboxes for a 2D beat-'em-up with swords and shields (Game Developer)](https://www.gamedeveloper.com/design/designing-great-hitboxes-for-a-2d-beat--em-up-with-swords-and-shields). Hitbox and hurtbox design thinking that applies in 3D too.
