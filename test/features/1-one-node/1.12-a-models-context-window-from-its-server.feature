@area-1.12
Feature: A Model's context window from its server
  A Model that declares no window takes its server's, read once when it is applied; a declared
  window is checked against it; a server that names none gives the default, and one that cannot be
  reached refuses an undeclared window; the window and where it came from are shown.

  @BS-597 @FS-610
  Scenario Outline: A Model that declares no window takes the one its server lists
    Given a test model server whose "/models" lists <listing>
    When the owner applies the Model "m1" with the model "tm" on that server and no "contextWindow"
    Then the window of "m1" version 1 is <tokens> with the source "served"
    And the server received one "GET /models", with no "Authorization" header, and no other request

    Examples:
      | listing                                                       | tokens |
      | the id "tm" with "meta.n_ctx" 16384                           | 16384  |
      | only the id "other" with "max_model_len" 24576                | 24576  |
      | the ids "tm" with "context_length" 40960 and "tm-big"         | 40960  |

  @BS-598 @FS-611
  Scenario: A Model on Claude Code's wire takes the window its run reports
    Given the fake claude reports "contextWindow" 1000000 for "haiku" in its result's "modelUsage"
    When the owner applies the Model "ch" on "claude-code:" with the model "haiku" and no "contextWindow"
    Then the fake claude ran once
    And the window of "ch" version 1 is 1000000 with the source "served"
    And the answer to the apply gives the cost of that run

  @BS-599 @FS-612
  Scenario Outline: A server that names no window gives the default
    Given <server>
    When the owner applies the Model "m1" on <endpoint> with the model "tm" and no "contextWindow"
    Then the window of "m1" version 1 is 8192 with the source "default"

    Examples:
      | server                                                                  | endpoint           |
      | a test model server whose "/models" lists the id "tm" with no window     | that server        |
      | the fake claude reports no "modelUsage" in its result                    | "claude-code:"     |

  @BS-600 @FS-613 @FS-616
  Scenario Outline: A server not reached refuses an undeclared window and leaves a declared one unchecked
    Given <server>
    When the owner applies the Model "m1" on that server with the model "tm" and <declared>
    Then <outcome>

    Examples:
      | server                                                 | declared                     | outcome                                                                                                   |
      | a closed port                                          | no "contextWindow"           | the apply is refused "window-not-read" naming the endpoint and the refused connection, and "m1" has no version |
      | a test model server answering "/models" with status 500 | no "contextWindow"           | the apply is refused "window-not-read" naming the status 500, and "m1" has no version                      |
      | a closed port                                          | "contextWindow" 32768        | the window of "m1" version 1 is 32768 with the source "declared", the answer warning "window-not-checked" naming the refused connection |

  @BS-601 @FS-614 @FS-615
  Scenario Outline: A declared window is checked against the served one
    Given a test model server whose "/models" lists the id "tm" with "meta.n_ctx" 16384
    When the owner applies the Model "m1" with the model "tm" on that server and "contextWindow" <declared>
    Then <outcome>

    Examples:
      | declared | outcome                                                                                              |
      | 32768    | the apply is refused "window-exceeds-served" naming 32768 and 16384, and "m1" has no version          |
      | 8192     | the window of "m1" version 1 is 8192 with the source "declared", the answer warning "window-below-served" naming 8192 and 16384 |
      | 16384    | the window of "m1" version 1 is 16384 with the source "declared", the answer carrying no warning      |

  @BS-602 @FS-617 @FS-618
  Scenario: A window is read once per version, and never for a version without an endpoint
    Given a test model server whose "/models" lists the id "tm" with "meta.n_ctx" 16384
    And the owner applied the Model "m1" with the model "tm" on that server and no "contextWindow"
    When the server's "meta.n_ctx" becomes 32768
    And the owner applies the same declaration of "m1" again
    And a job runs whose node "n1" on "m1" declares the budget "auto"
    And a job registers weights as "m2" version 1, a Model with no version yet, with no endpoint and the "contextWindow" 16384
    Then the server received one "GET /models"
    And the window of "m1" version 1 is 16384 with the source "served"
    And "n1" ran with a budget of 16384
    And the window of "m2" version 1 is 16384 with the source "declared"

  @BS-603 @FS-619
  Scenario Outline: Admission and requests use the window read from the server
    Given a test model server whose "/models" lists the id "tm" with "meta.n_ctx" 16384
    And the owner applied the Model "m1" with the model "tm" on that server and no "contextWindow"
    When a job is submitted whose node "n1" on "m1" declares <declares>
    Then <outcome>

    Examples:
      | declares                                              | outcome                                                                                    |
      | the budget 20000                                      | the job is rejected, the reason naming "n1" and 16384                                       |
      | the budget "auto" and an input of 60000 bytes          | "n1" runs with a budget of 16384, its request naming the input for "drome_read" and not carrying it |

  @BS-604 @FS-620
  Scenario: A Model version's window is shown with its source
    Given the Models "ms" with a served window, "md" with the default window and "mc" with a declared window
    When a job runs whose nodes use "ms", "md" and "mc"
    Then each Model's object gives its version's "window" with its tokens and its source
    And the job's report names, for each Model, its version, window and source
