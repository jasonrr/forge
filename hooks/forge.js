// forge's one hooks module for Claude Code, which loads one per plugin and one hook per event without a matcher:
// the inbox reader (inbox.js, a copy of engine/muster/claude_inbox/hooks/inbox.js).
// The events it hooks are registered here once.
import { registerInbox, inboxState, inboxStart, inboxCompose } from './inbox.js'

export function register(on) {
  const st = inboxState()
  registerInbox(on, st)
  on('session.start', ($, e, next) => inboxStart($, st, e, next))
  on('prompt.compose', ($, e, next) => inboxCompose($, st, e, next))
}
