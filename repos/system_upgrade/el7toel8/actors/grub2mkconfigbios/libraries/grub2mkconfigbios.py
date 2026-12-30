import os
import re

from leapp import reporting
from leapp.libraries.common.config import architecture
from leapp.libraries.stdlib import api, CalledProcessError, run
from leapp.models import FirmwareFacts

GRUB_CFG_PATH = '/boot/grub2/grub.cfg'

# The command itself, not "insmod blscfg" or the comments that mention it.
BLSCFG_COMMAND = re.compile(br'^\s*blscfg\b', re.MULTILINE)


def _has_blscfg_command(path):
    # Read as bytes: menu entry titles can hold any encoding.
    with open(path, 'rb') as grub_cfg:
        return bool(BLSCFG_COMMAND.search(grub_cfg.read()))


def process():
    """
    Regenerate grub.cfg on x86_64 BIOS systems if it does not load the BLS entries.

    See the docstring of the actor for how the file gets into that state.

    A grub.cfg that does load them is left alone, because grub2-mkconfig also
    resets the kernel command line in grubenv to the one in /etc/default/grub.
    """
    if not architecture.matches_architecture(architecture.ARCH_X86_64):
        return

    firmware_facts = next(api.consume(FirmwareFacts), None)
    if not firmware_facts or firmware_facts.firmware != 'bios':
        return

    if not os.path.isfile(GRUB_CFG_PATH):
        api.current_logger().warning('{} does not exist, not regenerating it.'.format(GRUB_CFG_PATH))
        return

    if _has_blscfg_command(GRUB_CFG_PATH):
        api.current_logger().debug('{} loads the BLS entries, leaving it as is.'.format(GRUB_CFG_PATH))
        return

    api.current_logger().info('{} does not load the BLS entries, regenerating it.'.format(GRUB_CFG_PATH))
    # Update grubenv too (no --no-grubenv-update): the tuned-profiles-cloudlinux
    # scriptlet has just added crashkernel to /etc/default/grub and enabled kdump.
    try:
        run(['grub2-mkconfig', '-o', GRUB_CFG_PATH])
    except (CalledProcessError, OSError) as e:
        api.current_logger().error('Failed to regenerate {}: {}'.format(GRUB_CFG_PATH, e))
        reporting.create_report([
            reporting.Title('Failed to regenerate GRUB2 configuration'),
            reporting.Summary(
                'The GRUB2 configuration in {} has no boot entries for the upgraded system, '
                'and Leapp failed to regenerate it. The system may stop at the GRUB prompt '
                'on the next boot. Error: {}'.format(GRUB_CFG_PATH, e)
            ),
            reporting.Groups([reporting.Groups.BOOT]),
            reporting.Severity(reporting.Severity.HIGH),
            reporting.Remediation(
                hint=(
                    'If the system does not boot, start it from rescue media, chroot into the '
                    'installed system and run: grub2-mkconfig -o {}'.format(GRUB_CFG_PATH)
                )
            ),
        ])
