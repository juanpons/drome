@area-7.16
Feature: A node's resources while its output is judged
  An attempt gives back its resources when its unit ends, before the Checks of its output
  contract start.

  @BS-744 @FS-761
  Scenario: An attempt gives back its resources before its output is judged
    Given a host of 2 processors
    And "n1" is a program node declaring 2 processors, that emits an output
    And the output contract of "n1" is a Check declaring 2 processors and a wait of 60 seconds, that passes every output
    When "n1" runs
    Then the Check of "n1" starts, and does not end "error" for want of its resources
    And "n1" succeeded
