@area-1.15
Feature: A VM sandbox drome ships
  A VM sandbox boots a fresh VM from a pinned disk item in the attempt's sandbox unit, runs
  commands in it and beside it, copies inputs into it, is reached on forwarded ports, gets KVM only
  where the host lists it, opens it through its group or fails, and is offered with drome's
  definition.

  @BS-632 @FS-656 @FS-663
  Scenario: Each attempt boots its own VM from the item as stored
    Given a VM sandbox declaring the description "OpenWrt 25.12.6."
    When the first attempt of "n1" boots it and runs "touch /root/mark" in the VM, and a second attempt boots it and runs "ls /root/mark" in the VM
    Then each boot answered a local port for 22 and for 80
    And the second attempt's "ls" found no "/root/mark"
    And the digest of the test image's item is unchanged
    And every request of "n1" offers the VM sandbox with a description naming "boot", "run", "vm", "put", 22 and 80, then "OpenWrt 25.12.6.", then the paragraph on inputs, and an "action" parameter whose enum is the four

  @BS-633 @FS-657
  Scenario Outline: The disk item is pinned, and read like an input
    When the owner applies a VM sandbox whose disk is <disk>, and a job granted it boots it
    Then <outcome>

    Examples:
      | disk                                                     | outcome                                                                           |
      | a digest no Dataset holds                                | the apply is refused "unknown-item"                                               |
      | the test image, labelled private to "p-1"                | the attempt's output is private to "p-1", and its lineage names the item's digest |

  @BS-634 @FS-658 @FS-659
  Scenario: Commands run in the VM and beside it, and an input is copied in
    Given "n1" reads the input "cfg"
    When "n1" boots the VM sandbox, calls "vm" with "cat /etc/hostname" and "run" with "hostname", puts "cfg" at "/tmp/cfg", calls "vm" with "cat /tmp/cfg", and puts "other"
    Then "vm" answered "testvm" and "run" answered the unit's hostname, which is not "testvm"
    And the "cat" of "/tmp/cfg" gave the bytes of "cfg"
    And the put of "other" was refused, naming "other"

  @BS-635 @FS-660
  Scenario: Code beside the VM reaches it on its forwarded port, and the VM reaches nothing else
    When "n1" boots the VM sandbox, calls "run" fetching the page on the local port answered for 80, and calls "vm" connecting to each destination of FS-51
    Then the fetch gave the test page
    And every connection from the VM was refused

  @BS-636 @FS-661
  Scenario Outline: KVM is given only where the host lists it
    Given the host's resources list no "kvm"
    When a job granted a VM sandbox declaring "kvm" <kvm> is submitted
    Then <outcome>

    Examples:
      | kvm   | outcome                                                                                                         |
      | true  | the job is refused "no-kvm"                                                                                      |
      | false | its VM boots, and neither its sandbox unit nor a program node's unit lists "/dev/kvm" among its devices          |

  @BS-637 @FS-662
  Scenario Outline: The driver logs in as the declared user
    Given a VM sandbox whose disk is <image><key>
    When "n1" boots it and calls "vm" with "id -un"
    Then the answer is "<user>"

    Examples:
      | image              | key                                          | user |
      | the test image     |                                              | root |
      | "test-key-image"   | , the user "t" and the key item of "vm-images" | t    |

  @BS-638 @FS-664
  Scenario: A stock image with a fixed address is reached at it
    Given the stock image, the OpenWrt image unchanged, whose LAN is fixed at "192.168.1.1", is an item of "vm-images"
    And a VM sandbox whose disk is the stock image, declaring the address "192.168.1.1"
    When "n1" boots it and calls "vm" with "uci get network.lan.ipaddr"
    Then the boot answered a local port for 22
    And the answer is "192.168.1.1/24"

  @BS-657 @FS-682
  Scenario: A unit given /dev/kvm opens it through its group
    Given the host's resources list "kvm", and its /dev/kvm is the KVM stand-in
    And a VM sandbox declaring "kvm" true
    When "n1" calls "run" opening "/dev/kvm" for reading and writing, before any boot
    Then the open succeeds

  @BS-658 @FS-683
  Scenario: A boot given KVM that cannot use it fails, and says how to emulate
    Given the host's resources list "kvm", and its /dev/kvm is the KVM stand-in
    And a VM sandbox declaring "kvm" true
    When "n1" boots it, then calls "vm" with "true"
    Then the boot answered the error "kvm-unusable", with a reason naming "vm.kvm: false"
    And the "vm" call answered that no VM is booted
