@area-7.7
Feature: A GPU of another vendor: CUDA
  A GPU names the host folders its units need and the backend it is driven by, an image of
  another backend is refused before it is probed, a probe reports what the host cannot, and
  academia computes on its image's backend in the precision the device has.

  Background:
    Given drome runs units on the host "h1", which has 1 GPU of kind "g1", driver "xe", kernel "6.8.0-test", vendor "0x8086" and device "0x7d55"

  @BS-585 @FS-602
  Scenario: A GPU's library folder is bound read-only into the units given it
    Given the GPU "g1" declares the library folder "L"
    And "n1" is a program node given 1 GPU, running the image "probe-ok", which reads "L/marker" and then writes a file into "L"
    And "n2" is a program node given no GPU, running the image "probe-ok", which looks for "L"
    When the job runs
    Then "n1" read the content of "marker", and its write failed, the folder being read-only
    And "n2" found no "L"
    And the hosts show "g1" with the library folder "L"

  @BS-586 @FS-603
  Scenario Outline: A library folder that is not one stops drome's start
    When drome is started with the GPU "g1" declaring the library folder "<path>"
    Then drome refuses to start, naming "g1" and "<path>"

    Examples:
      | path                   |
      | /no/such/drome-library |
      | relative/library       |
      | L/marker               |

  @BS-587 @FS-604
  Scenario: An image of a backend its GPU does not have is refused before any probe
    Given the GPU "g1" declares the backend "test"
    And "n1" is a program node given 1 GPU, running the image "backend-other"
    When the job is submitted
    Then the job is rejected "gpu-backend-mismatch", naming "n1", "backend-other", "other", "test" and "g1"
    And no probe is recorded
    And the hosts show "g1" with the backend "test"

  @BS-588 @FS-604
  Scenario: An image of its GPU's backend is probed and runs
    Given the GPU "g1" declares the backend "test"
    And "n1" is a program node given 1 GPU, running the image "probe-ok"
    When the job runs
    Then one probe is recorded, "passed", for the pair of "probe-ok" and "g1"
    And the attempt of "n1" starts

  @BS-589 @FS-604
  Scenario: A GPU that declares no backend leaves the image to its probe
    Given "n1" is a program node given 1 GPU, running the image "backend-other"
    When the job runs
    Then one probe is recorded, "passed", for the pair of "backend-other" and "g1"
    And the attempt of "n1" starts
    And the hosts show "g1" with a null backend

  @BS-590 @FS-605
  Scenario Outline: A probe's reported facts are recorded with its result
    Given "n1" is a program node given 1 GPU, running the image "<image>"
    When the job runs
    Then one probe is recorded, "passed", for the pair of "<image>" and "g1"
    And the probes show it reporting <reported>

    Examples:
      | image           | reported                                            |
      | probe-facts     | the facts "driver" as "610.74" and "capability" as "7.5" |
      | probe-facts-bad | no facts                                            |
      | probe-ok        | no facts                                            |

  @BS-591 @FS-606
  Scenario Outline: A GPU with no facts is probed again after each start
    Given drome also declares a stand-in GPU of kind "g2" that no seam names
    And the pair of "probe-ok" and "<gpu>" is recorded "passed"
    When drome is restarted
    And a job running "probe-ok" on "<gpu>" runs
    Then the probes list <count> for the pair of "probe-ok" and "<gpu>", each "passed"
    And the attempt starts

    Examples:
      | gpu | count       |
      | g1  | 1 result    |
      | g2  | 2 results   |
