# Advertising Intelligence — first implementation

Open `/advertising/overview`. Seven navigation entries now use the private creative library: overview, explorer, image, video, playable, comparison and bookmarks.

Members can add, edit and delete source-linked creative observations and bookmark them for their workspace. Search matches advertiser, network, country, copy and CTA; format pages filter saved records. Select two to four records on Comparison to inspect metadata side by side. Source and media links open separately; playable HTML is never executed inside the app.

Records and bookmarks are organization scoped and survive restarts. Viewer accounts are read-only. Dates and URLs are validated; source links are required. Counts describe only the supplied library. This version has manual entry, not bulk import, automatic advertising collection, inline media previews, AI analysis, impression measurement or spend estimates. Remaining sidebar entries retain their existing provider status. Google Play metadata is not an advertising dataset.

Validation: `pytest tests/backend/test_advertising.py`, frontend `advertising.test.tsx`, and the web production build. Backend checks cover CRUD, cross-organization isolation, filtering, bookmarks, authentication and invalid input. Frontend checks cover format/bookmark filtering and comparison selection/search.
