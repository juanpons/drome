@area-2.4
Feature: Effects across two nodes
  An agent's loop stays a derivation; the act is a program node of its own. A complaint about
  an input is repaired by re-deriving its producer, never by the consumer fixing it.

  Background:
    Given a job "j1" with the nodes "p1" and "n1"
    And the tool "probe-acts" of class "acts" is registered with compensation "none" and a reason
    And the test model "tm" is registered

  @BS-95 @FS-148
  Scenario: A proposal is carried out by the node declared for it
    Given "p1" is a derivation node with the model "tm", declaring "probe-acts" under proposes
    And "tm" responds with a call to "probe-acts" with arguments {"q": 1}
    And "n1" is a program effect node that carries out the proposal of "p1"
    When "j1" runs to completion
    Then "probe-acts" has received exactly 1 invocation, with arguments {"q": 1}
    And that invocation was made for an attempt of "n1"

  @BS-96 @FS-149
  Scenario: A proposal that changed is not carried out
    Given "p1" has proposed a call to "probe-acts" with arguments {"q": 1}
    And the proposal artifact is altered before "n1" reads it
    And "n1" is a program effect node that carries out the proposal of "p1"
    When "n1" runs
    Then "probe-acts" has received 0 invocations
    And the failure class of the attempt of "n1" is "policy"

  @BS-97 @FS-150 @FS-151 @FS-152
  Scenario: A complaint re-derives the producer, with the complaint as evidence
    Given "p1" has published an output that meets its contract
    And "n1" is a derivation node with the model "tm" that reads it
    And "tm" responds with a call to drome's "complain" tool on that input with a reason holding marker "M-WHY"
    When "n1" runs
    Then exactly 1 new attempt of "p1" starts
    And the first request of that attempt contains "M-WHY"
    And no attempt of "n1" starts before "p1" publishes a replacement
    And the next attempt of "n1" reads the replacement
