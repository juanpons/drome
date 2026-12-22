@area-12.3
Feature: academia taken by its pin
  drome names the academia it uses in one file, takes that release's image by its sum and its
  digest, lets the release's pull request move it, and holds no academia of its own.

  @BS-950 @FS-957
  Scenario: The pin names a release, and the suite runs it
    When the pin is read
    Then it names "version", "image", "archive", "archive_sha256", "cuda_image", "cuda_archive" and "cuda_archive_sha256", each once
    And its "image" is "academia:" and its "version", with a digest
    And the academia image the suite runs is the pin's "image", with its digest, in the namespace "drome"

  @BS-951 @FS-958
  Scenario Outline: The suite takes academia from its pin, by its sum and its digest
    Given a pin naming the archive of "small-image" <changed>
    When the suite takes academia from it into an empty namespace
    Then <outcome>

    Examples:
      | changed                                | outcome                                                                                              |
      | with its true sum and digest           | the namespace holds "small-image" with the pin's digest                                              |
      | with its "archive_sha256" changed      | it stops naming "archive_sha256" and both sums, and the namespace holds no image of that reference  |
      | with the digest of its "image" changed | it stops naming "image" and both digests, and the namespace holds no image of that reference        |

  @BS-952 @FS-958
  Scenario: An image the namespace holds is not downloaded again
    Given the suite has taken academia from a pin naming the archive of "small-image" into an empty namespace
    When it takes academia from that pin again
    Then nothing is downloaded, and the namespace holds "small-image" with the pin's digest

  @BS-953 @FS-959
  Scenario Outline: The lock lets the pin's bump through, and only it
    Given a pull request of "drome-coder" from the branch <branch>, changing <files>
    When the lock checks it
    Then <outcome>

    Examples:
      | branch            | files                                                       | outcome                                                                    |
      | "academia/0.10.1" | "tools/academia.pin" alone                                  | it passes                                                                  |
      | "academia/0.10.1" | "tools/academia.pin" and "tools/python/specs/check_lock.py" | it fails, naming "tools/academia.pin" and "tools/python/specs/check_lock.py" |
      | "build/x"         | "tools/academia.pin" alone                                  | it fails, naming "tools/academia.pin"                                      |

  @BS-954 @FS-960
  Scenario: drome's repository holds no academia
    When drome's repository is read
    Then it has no folder "code/academia"
    And no file under "code/", "test/" or "tools/", but "test/examples/", "test/use-cases/" and "test/features/", names "code/academia" or "academia/build.py"
    And every module "code/vm/" imports is of "code/vm/" or of Python's standard library
