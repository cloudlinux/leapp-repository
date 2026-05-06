from leapp.actors import Actor
from leapp.libraries.actor import grub2mkconfigbios
from leapp.models import FirmwareFacts, TransactionCompleted
from leapp.reporting import Report
from leapp.tags import IPUWorkflowTag, RPMUpgradePhaseTag


class Grub2MkconfigBios(Actor):
    """
    Regenerate grub.cfg on BIOS systems if the RPM transaction left it without boot entries.

    The EL8 grub2-mkconfig writes the blscfg command, which fills the boot menu
    from /boot/loader/entries, only if it finds a kernel in /boot. During the
    transaction there is a window with no kernel there: the EL7 one is already
    erased, and the EL8 one is copied to /boot only by the %posttrans scriptlet
    of kernel-core. The %posttrans scriptlet of tuned-profiles-cloudlinux runs
    grub2-mkconfig in that window on hosts with more than 16 GiB of RAM. Unless
    a rescue kernel is present in /boot, the resulting grub.cfg has no boot
    entries, and the system stops at the GRUB prompt after the upgrade.

    Nothing repairs the file later in the transaction: on x86_64, kernel-install
    does not regenerate grub.cfg when BLS is enabled.

    Consuming TransactionCompleted makes this actor run after all the
    scriptlets, when the EL8 kernel is in place.
    """

    name = 'grub2mkconfig_bios'
    consumes = (FirmwareFacts, TransactionCompleted)
    produces = (Report,)
    tags = (RPMUpgradePhaseTag, IPUWorkflowTag)

    def process(self):
        grub2mkconfigbios.process()
