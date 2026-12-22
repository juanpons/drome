@area-8.4
Feature: A node's kind, inferred
  A node that declares a program is a program node, any other an agent node, and the kind drome
  inferred is recorded.

  Background:
    Given the test model "tm" is registered

  @BS-375 @FS-440
  Scenario: A node's kind is inferred from what it declares
    When a job is submitted whose node "a1" declares the model "tm" and its task and no kind, and whose node "p1" declares a program and no kind
    Then it is admitted, recording "a1" as inferred an agent node and "p1" as inferred a program node
    And "a1" runs in drome's agent loop, and "p1" runs its program

  @BS-376 @FS-440
  Scenario: The kind is inferred before the Role, and a declared kind is kept
    Given a Role "default" in "shared" declaring the model "tm"
    When a job is submitted whose node "a1" declares its task and nothing else, and whose node "p2" declares "executes: program" and a program
    Then "a1" runs on "tm"
    And the admission records an inferred kind for "a1" alone
