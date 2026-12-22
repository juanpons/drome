@area-1.18
Feature: A fenced JSON answer
  An agent's answer that is exactly one fenced block, under a contract naming drome/json, is
  judged and published without its fence, and the check's record says so.

  @BS-745 @FS-762
  Scenario Outline: An agent's answer that is one fenced block is published without its fence
    Given "n1" is <node> whose output contract is the Check "<check>"
    And it emits <emitted>
    When its output is checked
    Then <outcome>

    Examples:
      | node              | check          | emitted                                                    | outcome                                                                                                              |
      | an agent node     | drome/json     | {"a": 1} fenced with the language "json"                   | the output of "n1" is exactly {"a": 1}, and the check's record says a fence was removed and names the digest emitted |
      | an agent node     | drome/json     | {"a": 1} fenced with no language                           | the output of "n1" is exactly {"a": 1}, and the check's record says a fence was removed and names the digest emitted |
      | an agent node     | drome/json     | a sentence, then {"a": 1} fenced with the language "json"  | the check fails, and "n1" has no output                                                                              |
      | a program node    | drome/json     | {"a": 1} fenced with the language "json"                   | the check fails, and "n1" has no output                                                                              |
      | an agent node     | drome/nonempty | {"a": 1} fenced with the language "json"                   | the output of "n1" is the fenced answer as emitted                                                                   |
