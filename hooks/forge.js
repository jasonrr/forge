// forge's one hooks module for Claude Code, which loads one per plugin and one hook per event without a matcher:
// the show tool (show.js) and the inbox reader (inbox.js, a copy of engine/muster/claude_inbox/hooks/inbox.js).
// The events both hook are registered here once and call show first, then the inbox.
import { registerShow, showStart, showCompose } from './show.js'
import { registerInbox, inboxState, inboxStart, inboxCompose } from './inbox.js'

export function register(on) {
  const st = inboxState()
  registerShow(on)
  registerInbox(on, st)
  on('session.start', ($, e, next) => showStart($, e, (e2) => inboxStart($, st, e2, next)))
  on('prompt.compose', ($, e, next) => inboxCompose($, st, e, (e2) => showCompose($, e2, next)))
}
