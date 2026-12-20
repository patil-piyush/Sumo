# 09. UI Design

## Style
- Minimal, dark, Spotify-like (dark neutral surfaces, one accent color, generous spacing, rounded cards)
- Do not copy Spotify logos or trade dress; follow Spotify's developer design/attribution guidelines when displaying Spotify content (**VERIFY**)
- Show album art and links back to Spotify where the guidelines require

## Layout (desktop)
- Left sidebar: navigation (Chat, Playlists, Settings) and your playlist list
- Main area: current screen
- Bottom bar: now-playing mini player (always visible)
- Top-right: voice status indicator and mic state

## Screens
### Chat / command box
- Message list (user, agent, tool activity chips such as "Searching..." and "Playing...")
- Text input plus push-to-talk button
- Approval cards for agent-proposed actions (Approve / Edit / Decline)
- Quick action chips (optional)
### Now playing
- Album art, title, artist, progress bar, play/pause, next, previous, shuffle, volume, device selector
- Updates live via WebSocket
### Playlist view
- List of your playlists; opening one shows tracks with play, like, remove (own/collaborative only)
- Generated playlist preview before creation when approval is required
### Settings
- Model provider/model and API keys
- Include new songs toggle
- Allow auto-create toggle
- Wake phrase, sensitivity, voice replies, TTS voice
- Playback device preference
- Memory: view/export/delete
- Spotify connection status and reconnect

## States and feedback
- Voice states: idle, listening, thinking, speaking (distinct visual cues)
- Clear empty/error states: no device, not logged in, Premium required, model offline
- Loading skeletons for playlists

## Accessibility
- Keyboard navigation, focus states, sufficient contrast
- Captions: all spoken replies also appear as text

## Out of scope for v1 UI
- Lyrics view, social features, themes other than dark
