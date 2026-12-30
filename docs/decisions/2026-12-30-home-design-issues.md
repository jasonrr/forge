# Show every issue a design names in Home

Issue: #1064

Running Home’s tracks function with the end-of-run lifecycle design yields six closing references starting with #1022. The broader references include two pull requests cited as background. The row’s trackFacts takes only the first closing number. Draft rows discard the entire list.

Show the distinct closing references and explicit design issue lists in the Issue column. Keep the existing fallback for work with only a mention. Use the owning checkout for links and leave numbers as text when the owner is unknown. Keep the rules for starting work and marking an issue as being built unchanged.

## Deviations

- T1 commits ae59d396, bb35b81f and ca79b63a — deviation: on a phone the Issue cell scrolls horizontally to keep closed rows the same height and each link 44 pixels tall. Wider rows wrap. — not fixed: none
