@area-4.9
Feature: A node that never asks
  A node declaring requests none is not offered the class request, and a call naming it is a tool
  error, with no question raised; a node declaring nothing asks as before.

  @BS-685 @FS-704
  Scenario Outline: A node declaring requests none cannot ask, and goes on
    Given <node> is a derivation node on "tm" that declares <requests>
    And "tm" answers <node> with a call of "end" with class "request" and to "session", then with a final answer
    When <node> runs
    Then <offer>
    And <outcome>

    Examples:
      | node | requests        | offer                                                     | outcome                                                                                              |
      | "n1" | requests "none" | the requests of "n1" offer "end" with no class "request"  | the call is answered "bad-arguments", no question is raised, and "n1" succeeds with its final answer |
      | "n2" | nothing         | the requests of "n2" offer "end" with the class "request" | the attempt of "n2" ends "blocked", with exactly 1 open question, to "session"                       |
