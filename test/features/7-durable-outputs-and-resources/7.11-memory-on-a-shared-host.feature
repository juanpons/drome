@area-7.11
Feature: Memory on a shared host
  drome gives an attempt only memory the host has available, shows what is in use outside it, has
  the kernel take a unit before drome, and retries an attempt the kernel took.

  @BS-708 @FS-729
  Scenario: An attempt waits for memory the host does not have available
    Given drome runs units on the host "h1", which reports 16 GiB of memory and 2 GiB of it available
    And "t1" is a program node declaring 4 GiB of memory
    When "t1" becomes ready
    Then "t1" is recorded waiting on memory, with 2048 MiB free
    And no unit of "t1" is started
    And within 15 seconds of "h1" reporting 8 GiB available, "t1" starts

  @BS-709 @FS-729
  Scenario: Memory given to a running unit and not yet used is not given twice
    Given drome runs units on the host "h1", which reports 16 GiB of memory and 6 GiB of it available
    And "t1" and "t2" are program nodes each declaring 4 GiB of memory, and "t1" is running
    When "t2" becomes ready
    Then "t2" is recorded waiting on memory until "t1" ends
    And "t2" then starts

  @BS-710 @FS-729
  Scenario: Past its declared wait, a node says it waits for memory
    Given drome runs units on the host "h1", which reports 16 GiB of memory and 2 GiB of it available
    And "t1" is a program node declaring 4 GiB of memory and a wait of 60 seconds
    When "t1" has waited 60 seconds on the test clock
    Then "t1" is blocked with exactly 1 open question, naming memory

  @BS-711 @FS-730
  Scenario: hosts shows the memory in use outside drome
    Given drome runs units on the host "h1", which reports 16 GiB of memory and 2 GiB of it available
    When "GET /v0/hosts" is read
    Then the host "h1" has "memoryMiB" 16384, "memoryOutsideMiB" 14336 and free "memoryMiB" 2048

  @BS-712 @FS-731
  Scenario Outline: The kernel takes a unit before it takes drome
    When <unit> is running
    Then every process of that unit has the oom_score_adj 500
    And the drome process has a lower oom_score_adj

    Examples:
      | unit                                  |
      | the unit of a program node            |
      | the loop unit of a derivation node    |
      | the sandbox unit of a derivation node |
      | the unit of a Check                   |

  @BS-713 @FS-732
  Scenario: An attempt killed when the host ran out of memory is retried
    Given "t1" is a program node declaring 1 GiB of memory, and "t1" is running
    When the kernel kills a process of the unit of "t1" in a host-wide out-of-memory
    Then the first attempt of "t1" is recorded failed with class "transient" and source "structural"
    And its reason begins "host-memory"
    And a second attempt of "t1" starts
