@area-7.6
Feature: An image's GPU, proven on the host
  An image says what GPU backend it needs and how to prove it, the host says what driver it has,
  and drome proves each pair once before using it.

  Background:
    Given drome runs units on the host "h1", which has 1 GPU of kind "g1", driver "xe", kernel "6.8.0-test", vendor "0x8086" and device "0x7d55"

  @BS-565 @FS-584
  Scenario: An image with no probe is never probed
    Given "n1" is a program node given 1 GPU, running the image "plain"
    When the job runs
    Then the attempt of "n1" starts, and no probe is recorded

  @BS-566 @FS-584
  Scenario: A probe label that is not a command fails its pair
    Given "n1" is a program node given 1 GPU, running an image whose "org.drome.gpu.probe" label is "not json"
    When the job runs
    Then the pair of that image and "g1" is recorded "failed", the reason naming "org.drome.gpu.probe"
    And the attempt of "n1" never starts

  @BS-567 @FS-585
  Scenario: The hosts show each GPU's driver and device
    Given drome also declares a stand-in GPU of kind "g2" that no seam names
    When "owner" reads the hosts
    Then "g1" shows driver "xe", kernel "6.8.0-test", vendor "0x8086" and device "0x7d55"
    And "g2" shows a null driver, kernel, vendor and device

  @BS-568 @FS-586
  Scenario: A pair is probed once, before its first attempt
    Given "j1" and "j2" each have a program node given 1 GPU, running the image "probe-ok"
    When "j1" runs, and then "j2" runs
    Then one probe is recorded, "passed", naming the digest of "probe-ok", the backend "test", the user-space "test 1.0" and the facts of "g1"
    And the probe is recorded before the attempt of "j1" starts
    And the attempt of "j2" starts with no probe

  @BS-569 @FS-587
  Scenario Outline: A pair that failed is refused, naming both
    Given "n1" is a program node given 1 GPU, running the image "<image>"
    When the job runs, and then a second job with the same node is submitted
    Then the attempt of "n1" ends with class "capability", the reason naming the image, "xe", "6.8.0-test" and "0x8086:0x7d55"<more>
    And no unit of that attempt was ever created
    And the second job is rejected "gpu-probe-failed", naming the same, before any attempt

    Examples:
      | image      | more                            |
      | probe-bad  |                                 |
      | probe-slow | , and the time limit of 5 s     |

  @BS-570 @FS-588
  Scenario Outline: A changed image or driver is probed again
    Given the pair of "<image>" and "g1" is recorded "<before>"
    When <change>
    And a job running "<image>" on "g1" is submitted
    Then the job is admitted, a new probe is recorded "passed" for the new pair, and its attempt starts
    And the probes still list the old pair as "<before>"

    Examples:
      | image     | before | change                                                      |
      | probe-bad | failed | "probe-bad" is rebuilt, under the same name, with a probe that exits 0 |
      | probe-ok  | passed | drome is restarted with the kernel of "g1" as "6.8.0-test2" |

  @BS-571 @FS-589
  Scenario: Only the owner clears a probe's result
    Given the pair of "probe-bad" and "g1" is recorded "failed"
    When "member-1" clears it, and then "owner" clears it
    Then the member's clearing is refused, and the result stood until the owner's
    And a job running "probe-bad" on "g1" is then admitted and probed again
