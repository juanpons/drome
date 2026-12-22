@area-7.8
Feature: academia checks a training file
  A Check running academia validate fails the node that wrote a bad file, and the next attempt
  fixes it.

  @BS-616 @FS-634
  Scenario: A Check running validate fails the node that wrote a bad file, and the next attempt fixes it
    Given the Check "fmt" runs "academia validate --kind chat /run/drome/output" in the academia image the pin names
    And "n1" is an agent node declaring the Check "fmt" and "seeFailure"
    And "n1" declares the escalation pool "m1" and "m2"
    And the policy of "j1" allows escalation to "m1" and "m2"
    And the test model's first answer for "n1" is a JSON Lines file whose lines 2 and 5 are not training examples, and its second the same file fixed
    When the job runs
    Then the first attempt of "n1" failed "fmt", the report naming lines 2 and 5
    And the second attempt's request carried that report
    And the second attempt's output passed "fmt"
