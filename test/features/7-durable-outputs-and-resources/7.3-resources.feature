@area-7.3
Feature: Resources
  A program node gets what it declares, waits rather than starts short, and cannot outrun its
  limits.

  Background:
    Given drome runs units on the host "h1", which has 1 GPU
    And the policy allows at most 2 GPUs per node
    And the policy declares a default resource wait of 600 seconds

  @BS-247 @FS-335
  Scenario: A program node's unit gets what it declares
    Given "t1" is a program node declaring 4 processors, 16 GiB of memory and 1 GPU
    When "t1" runs and reports what its unit sees
    Then it reports 4 processors, 16 GiB of memory and 1 GPU

  @BS-531 @FS-335
  Scenario: A program node's unit can open its GPU
    Given "t1" is a program node declaring 1 GPU
    And the host gives the GPU's device nodes only to their owner and their group, neither of them the unit's user
    When "t1" runs and opens each of its GPU's device nodes for reading and writing
    Then every open succeeds

  @BS-248 @FS-336
  Scenario Outline: Resources beyond the policy or any host are rejected
    Given "t1" is a program node declaring <gpus> GPUs
    When its job is submitted
    Then the job is rejected, naming <reason>
    And no attempt of it exists

    Examples:
      | gpus | reason                    |
      | 3    | the policy's limit        |
      | 2    | that no host offers them  |

  @BS-286 @FS-336
  Scenario: A kind of GPU no host offers is rejected
    Given "t1" is a program node declaring 1 GPU of the kind "gpu-xl", which no host offers
    When its job is submitted
    Then the job is rejected, naming the GPUs
    And no attempt of it exists

  @BS-249 @FS-337
  Scenario: An attempt waits for its resources, and never starts short
    Given "t1" and "t2" are program nodes each declaring 1 GPU, and "t1" is running
    When "t2" becomes ready
    Then "t2" is recorded waiting on the GPU until "t1" ends
    And "t2" then starts with the GPU

  @BS-250 @FS-337 @FS-338
  Scenario: Past its declared wait, a node blocks and says what it waits for
    Given "t1" and "t2" are program nodes each declaring 1 GPU, and "t2" declares a wait of 60 seconds
    And "t1" is running and will outlast the wait
    When "t2" has waited 60 seconds on the test clock
    Then "t2" is blocked with exactly 1 open question, naming the GPU

  @BS-251 @FS-339
  Scenario: A run-time limit is kept
    Given "t1" is a program node declaring a run-time limit of 60 seconds and a checkpoint "state.json"
    And its program runs longer than that
    When 60 seconds pass on the test clock
    Then the attempt of "t1" is stopped and its unit removed
    And its checkpoint "state.json" is kept
    And the failure class of that attempt is "budget", and "t1" is blocked

  @BS-252 @FS-340
  Scenario: A memory limit is kept, for the attempt that broke it alone
    Given "t1" is a program node declaring 1 GiB of memory, and "t2" runs on the same host
    When the program of "t1" allocates past 1 GiB
    Then the attempt of "t1" is stopped, with the failure class "budget"
    And the attempt of "t2" runs on

  @BS-534 @FS-561
  Scenario: An attempt stopped at its limit records the host's load over its run
    Given "slow" is a program node with a run-time limit of 3 seconds that sleeps for 10
    When "slow" runs once on a quiet host, and once while half the host's CPUs are kept busy outside drome
    Then both attempts end with the failure class "budget"
    And the loaded attempt's record gives the host's CPUs at least 0.4 busy, more than the quiet one's
    And both records give drome's own share under 0.1

  @BS-536 @FS-563
  Scenario: A unit's scratch space is what its node declares, and goes with it
    Given "t1" is a program node declaring 64 MiB of disk
    When the program of "t1" writes 48 MiB into "/work", and then 32 MiB more
    Then its first write succeeded and its second failed for lack of space
    And once its attempt has ended, its scratch directory is gone from the host

  @BS-537 @FS-563
  Scenario: Scratch space is waited for, and refused when no host has it
    Given drome runs units on a host declaring 1000 MiB of disk
    And "t1" and "t2" are program nodes each declaring 600 MiB of disk, and "t1" is running
    When "t2" becomes ready, and a job whose node declares 2000 MiB of disk is applied
    Then "t2" is recorded waiting on disk until "t1" ends
    And the job declaring 2000 MiB is rejected at admission, naming "diskMiB"

  @BS-538 @FS-563
  Scenario: A Check's scratch space is what it declares, and goes with it
    Given the Check "c1" declares 64 MiB of disk
    And it writes 48 MiB into "/work", then 32 MiB more, and passes when the second write failed
    When "c1" checks an output of "j1"
    Then its result is pass
    And once it has ended, its scratch directory is gone from the host
