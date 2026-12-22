@area-10.12
Feature: The two tools from a client that is no drome
  The agora answers a client of the older revision as one of the modern.

  @BS-847 @FS-858
  Scenario: The agora is used in the older revision
    Given "agora serve" is started on the test host
    When a client of the older revision opens it and calls "create", "join", "post" and "messages" with a participant's token
    Then the handshake answers the version "2025-06-18"
    And the message is read back as posted, with its number
