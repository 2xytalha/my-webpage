# 2xytalha app source

One catalog for AltStore Classic and SideStore. Add this URL in Sources:

```text
https://raw.githubusercontent.com/2xytalha/my-webpage/main/sideload/source.json
```

Apps: [SwipeClean](https://github.com/2xytalha/SwipeClean) [Nurturia](https://github.com/2xytalha/Nurturia), and [Loglet](https://github.com/2xytalha/Loglet) (v1.5.1 or later, once a verified release is available).
The source lists verified unsigned iPhone IPA releases; the installation tool signs them. Not AltStore PAL.
Nurturia 0.x uses a different bundle identifier and is excluded. Existing SwipeClean-only source users can remove the old source and add this shared source without uninstalling their app.

## Maintenance
Register a new native iOS app in [apps.json](apps.json) with its public GitHub release repository, bundle identifier, icon, category and reviewed entitlements. Publish a single unsigned IPA per semantic release tag. The [workflow](../.github/workflows/update-app-source.yml) checks releases hourly and on manual dispatch or registry changes, verifies asset sizes, digests (when supplied), and Info.plist metadata, then updates the catalog. No cross-repository write token is required. Scheduled runs may be delayed by GitHub. New apps with extensions or different entitlements require review before listing.

Source schema: [AltStore documentation](https://faq.altstore.io/developers/make-a-source).
