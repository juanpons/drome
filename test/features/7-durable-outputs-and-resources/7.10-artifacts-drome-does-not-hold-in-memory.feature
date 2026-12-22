@area-7.10
Feature: Artifacts drome does not hold in memory
  What drome must know of an artifact it learns from its size, or from the stored file as it reads
  it: its own memory does not grow by the size of what passes through.

  @BS-706 @FS-727
  Scenario Outline: drome's memory does not grow by the size of an artifact it handles
    Given drome's peak resident memory is noted
    When <handling>
    Then drome's peak resident memory has grown by less than 256 MiB

    Examples:
      | handling                                                                                                                                             |
      | a job registers a test weights artifact of 1 GiB as the next version of the Model "tm-reg", its comparison runs, and the owner allows it               |
      | a program node declaring no output contract emits 1 GiB of random bytes, and its output is published                                                 |
      | a program node whose output contract is the check "drome/json" emits one JSON string of 1 GiB, and its output is published                           |
      | a derivation node on "tm" whose input is an artifact of 1 GiB of text makes its first request                                                        |
      | an amending derivation node on "tm" whose first attempt published 1 GiB as its output "code" starts its second attempt and makes its first request   |
      | a derivation node on "tm", under a policy that spills results over 65536 bytes, reads an artifact of 1 GiB with drome_read                           |
      | a judge ranks the two candidates of "n1", each 1 GiB of text                                                                                         |

  @BS-707 @FS-728
  Scenario Outline: A read of a large artifact gives its head, its tail and its own reference
    Given the policy of "j1" spills results over 65536 bytes, keeping 4096 bytes of head and 4096 bytes of tail
    And "big" is an artifact of 1048576 bytes that <reader> may read
    When <reader> reads "big" with drome_read
    Then the next request of <reader> carries exactly the first and last 4096 bytes of "big" and a reference
    And that reference is the digest of "big"
    And the stored result of that call is smaller than 65536 bytes

    Examples:
      | reader                       |
      | the attempt of "n1"          |
      | the acceptance judge of "j1" |
