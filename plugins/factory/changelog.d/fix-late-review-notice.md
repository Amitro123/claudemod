- Fixed: a review's findings message that arrives after the session already handled the review from its record (it waits for the turn to end, and the skeptic's report starts a turn first) now says how to tell: if outcomes were already reported, it is a copy. The outcome tool's answer, once every finding has one, says the same.
- The copy line counts only a report of every finding of that review, named by its ids and record: a partial
  report, or an earlier round's (ids restart at F1), still gets the findings handled.
