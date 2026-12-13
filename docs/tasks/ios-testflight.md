# Native iOS for L, then TestFlight

**Status (2026-12-13): planned, not started.** Recommended, not yet decided:
put the native iOS app on L's iPhone by cable while Mike has the phone in
hand, keep the web app on her home screen as a backup, then move her to
TestFlight once Taylor has tried it there. Written from a side conversation
about web against native, after the web client's iPhone gaps showed up in
real use (2026-12-12).

## Now: cable build or the home-screen web app

The recommendation is the cable build, with the web app kept as a fallback.

- **A cable build doesn't go stale quickly.** A Debug build signed by Mike's
  paid team lasts about a year, and the box keeps updating underneath it.
  The server has no minimum-version check, so an older app keeps working
  unless an API change breaks it. Being "stuck" means missing new app
  features, not losing the app.
- **The native app is better on exactly what went wrong.** Voice mode works
  with the phone on silent; on the web it is still muted there, because
  claiming Safari's play-and-record session made voice mode record silence
  (`web/src/lib/audioSession.ts`). The web now has send-while-dictating,
  the long-press menu and previews on silent, but native had them first.
- **One-time cost while the phone is at hand:** register it to the team
  (Xcode does that the first time it is plugged in), turn on Developer Mode
  (Settings → Privacy & Security, then restart), install, and pair to her
  box. Debug builds use Apple's sandbox push service, which matches what
  the boxes run now.
- **The web app stays as a fallback.** If the native build ever breaks, she
  has something that updates with the box.

When the web app would be the better call: if nobody can get to the phone
again for months and app-side changes are expected that she'd miss. Even
then, the native app's problems would be missing features, not breakage.

## Then: TestFlight, Taylor first

1. **Clear the licence blocker.** FluidAudio bundles about 1 MB of
   GPL-derived data (`dependency-licenses.md`), which blocks any build that
   is handed out.
2. **Create the App Store Connect app record** for the existing bundle IDs.
   The share extension is signed for distribution along with the app.
3. **Archive and upload a Release build**, with a higher build number each
   time.
4. **Push:** switch Taylor's instance to Apple's production push service,
   same `.p8` key and topic. Decide whether Mike's own phone moves to
   TestFlight too or stays on Debug with the sandbox.
5. **Add Taylor as an internal tester** (no review), install from
   TestFlight, and confirm chat, voice and push notifications.
6. **Write down the upload step** so a quarterly refresh is routine:
   TestFlight builds expire after 90 days.

## Then: move L over

1. Switch her instance to production push.
2. Invite her as an external tester by email. The first build of each
   version gets Apple's beta review, about a day. She installs the
   TestFlight app and taps the link.
3. Replace the cable build. Installing the TestFlight build over it may keep
   the pairing or may need a re-pair; plan for a re-pair over a call.
4. From then on, updates arrive over the air, with no laptop or cable.
