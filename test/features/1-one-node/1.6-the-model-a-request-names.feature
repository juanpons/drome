@area-1.6
Feature: The model a request names
  A Model's name is the owner's; what its endpoint is asked for is declared in its spec and sent
  as it is written.

  @BS-347 @FS-414
  Scenario Outline: A request asks for the model its Model declares
    Given a job "j1" with one node "n1"
    And the test model "tm" is registered, asking its endpoint for the model "<asked>"
    And "n1" is a derivation node with the model "tm"
    When the job holding "n1" runs to completion
    Then every request "tm" received names the model "<asked>"

    Examples:
      | asked                 |
      | gemma4:e2b-text       |
      | openai/gpt-oss-20b    |
      | qwen/qwen3.8-27b:free |

  @BS-348 @FS-414
  Scenario: A judge's request asks for the model its Model declares
    Given a job "j1" with the node "w1" of width 3 and its fuse "f1"
    And the test model "tm" is registered
    And the test model "tj" is registered, asking its endpoint for the model "judge/ranker:v2"
    And "f1" declares the check "chk-schema", validated for 4 candidates, and the judge "tj"
    And each attempt of "w1" publishes a candidate with its own marker
    And "chk-schema" passes every candidate
    When "f1" runs to completion
    Then every request "tj" received names the model "judge/ranker:v2"

  @BS-349 @FS-415
  Scenario Outline: A Model that declares an endpoint declares the model it asks for
    When the Model "m1" is registered with <declared>
    Then the registration is <outcome>

    Examples:
      | declared                                     | outcome                                          |
      | an endpoint and no model to ask for          | refused, the reason naming the field "model"     |
      | an endpoint and the model "gemma4:e2b-text"  | accepted                                         |

  @BS-366 @FS-433
  Scenario: A Model at an https endpoint is reached over TLS
    Given a job "j1" with one node "n1"
    And the test model "tm" is registered, served over https with a certificate drome's host trusts
    And "n1" is a derivation node with the model "tm"
    When the job holding "n1" runs to completion
    Then "n1" is recorded "success"

  @BS-466 @FS-510
  Scenario: A Model without tool calls is sent no tools
    Given a job "j1" with one node "n1"
    And the test model "tm" is registered without tool calls
    And "n1" is a derivation node with the model "tm"
    When the job holding "n1" runs to completion
    Then no request "tm" received carries tools or a tool choice
    And "n1" is recorded "success"

  @BS-467 @FS-510
  Scenario Outline: A Model without tool calls serves no node that needs a tool call
    Given the test model "tm" is registered without tool calls
    And the test model "m2" is registered
    And the tool "probe-reads" of class "reads" is registered
    And the Dataset "ds-history" is registered
    When a job whose node "n1" has "tm" <as> and <needs> is submitted
    Then it is refused, the reason naming "n1", "tm" and "<field>"

    Examples:
      | as                                 | needs                              | field      |
      | as its model                       | is granted the tool "probe-reads"  | tools      |
      | as its model                       | appends to "ds-history"            | appendsTo  |
      | in its escalation pool after "m2"  | is granted the tool "probe-reads"  | tools      |
