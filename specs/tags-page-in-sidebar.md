# Spec: Tags page in the sidebar

## Objective

Tag management moves off the Profile page into its own page, `/tags`, reachable from the main sidebar navigation.

**User story:** As a user, I open "Tags" in the left navigation to add, rename, and delete tags, without going through the user menu and Profile.

## Behavior

- New route `/tags` (behind `ProtectedRoute`) renders `TagsPage`.
- The sidebar main navigation lists, in order: Dashboard, Accounts, Transactions, Tags, Classifier. Tags uses the lucide `TagsIcon`.
- The header title on `/tags` is "Tags".
- `TagsPage` keeps the existing tag card unchanged: count badge, add form (trimmed label), inline rename (Escape cancels), delete with confirmation, loading, empty, and error states.
- Tag writes still invalidate `["tags"]` and `["transactions"]`. The page reads tags with the shared `useTags` query (`["tags"]`).
- The Profile page keeps only the Account and Appearance cards.

## Out of scope

Backend tag routes, tag behavior, and the user menu.

## Testing

- `frontend/tests/TagsPage.test.tsx` covers the tag cases moved from `ProfilePage.test.tsx`.
- `ProfilePage.test.tsx` keeps the user and theme cases and asserts there is no tag management.
- `AppShell.test.tsx` checks the five navigation links and that the Tags link shows the "Tags" title.
