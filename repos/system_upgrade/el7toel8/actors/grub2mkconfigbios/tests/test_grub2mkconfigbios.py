import pytest

from leapp import reporting
from leapp.libraries.actor import grub2mkconfigbios
from leapp.libraries.common import testutils
from leapp.libraries.common.config import architecture
from leapp.libraries.stdlib import api, CalledProcessError
from leapp.models import FirmwareFacts

# What the el8 grub2-mkconfig writes when /boot holds no kernel: the 10_linux
# section is there, but empty.
CFG_WITHOUT_ENTRIES = """\
### BEGIN /etc/grub.d/08_fallback_counting ###
insmod increment
### END /etc/grub.d/08_fallback_counting ###

### BEGIN /etc/grub.d/10_linux ###

### END /etc/grub.d/10_linux ###
"""

# The same, on a host where another section still provides an entry.
CFG_WITH_FOREIGN_ENTRY_ONLY = CFG_WITHOUT_ENTRIES + """\
### BEGIN /etc/grub.d/30_os-prober ###
menuentry 'Another system' {
  chainloader +1
}
### END /etc/grub.d/30_os-prober ###
"""

# The word appears, but the command that fills the menu does not.
CFG_WITHOUT_BLSCFG_COMMAND = """\
### BEGIN /etc/grub.d/10_linux ###
# The blscfg command parses the BootLoaderSpec files stored in /boot/loader/entries and
# populates the boot menu.
insmod blscfg
### END /etc/grub.d/10_linux ###
"""

CFG_WITH_BLSCFG = """\
### BEGIN /etc/grub.d/10_linux ###
insmod blscfg
blscfg
### END /etc/grub.d/10_linux ###
"""


class MockedRun(object):
    def __init__(self, error=None):
        self.commands = []
        self.error = error

    def __call__(self, cmd, *args, **kwargs):
        self.commands.append(cmd)
        if self.error:
            raise self.error
        return {}


@pytest.fixture
def run_actor(monkeypatch, tmpdir):
    """
    Run the actor's library against a grub.cfg with the given content (None: no such file).

    Return the path of the config and the commands that were run.
    """
    def _run_actor(content, arch=architecture.ARCH_X86_64, firmware='bios', error=None):
        grub_cfg = tmpdir.join('grub.cfg')
        if content is not None:
            grub_cfg.write(content)
        msgs = [FirmwareFacts(firmware=firmware)] if firmware else []
        mocked_run = MockedRun(error)
        monkeypatch.setattr(grub2mkconfigbios, 'GRUB_CFG_PATH', str(grub_cfg))
        monkeypatch.setattr(grub2mkconfigbios, 'run', mocked_run)
        monkeypatch.setattr(reporting, 'create_report', testutils.create_report_mocked())
        monkeypatch.setattr(api, 'current_logger', testutils.logger_mocked())
        monkeypatch.setattr(api, 'current_actor', testutils.CurrentActorMocked(msgs=msgs, arch=arch))
        grub2mkconfigbios.process()
        return str(grub_cfg), mocked_run.commands
    return _run_actor


@pytest.mark.parametrize('content', [
    CFG_WITHOUT_ENTRIES,
    CFG_WITH_FOREIGN_ENTRY_ONLY,
    CFG_WITHOUT_BLSCFG_COMMAND,
    '',
])
def test_config_without_blscfg_is_regenerated(run_actor, content):
    grub_cfg, commands = run_actor(content)
    assert commands == [['grub2-mkconfig', '-o', grub_cfg]]
    assert not reporting.create_report.called


def test_config_with_blscfg_is_left_alone(run_actor):
    _, commands = run_actor(CFG_WITH_BLSCFG)
    assert not commands
    assert not reporting.create_report.called


@pytest.mark.parametrize('arch,firmware', [
    (architecture.ARCH_X86_64, 'efi'),
    (architecture.ARCH_X86_64, None),
    (architecture.ARCH_PPC64LE, 'bios'),
    (architecture.ARCH_S390X, 'bios'),
])
def test_other_platforms_are_left_alone(run_actor, arch, firmware):
    _, commands = run_actor(CFG_WITHOUT_ENTRIES, arch=arch, firmware=firmware)
    assert not commands


def test_missing_config_is_left_alone(run_actor):
    _, commands = run_actor(None)
    assert not commands


@pytest.mark.parametrize('error', [
    CalledProcessError(message='failed', command=['grub2-mkconfig'], result={'exit_code': 1}),
    OSError('No such file or directory'),
])
def test_failed_regeneration_is_reported(run_actor, error):
    run_actor(CFG_WITHOUT_ENTRIES, error=error)
    assert api.current_logger.errmsg
    assert reporting.create_report.called == 1
    assert reporting.create_report.report_fields['title'] == 'Failed to regenerate GRUB2 configuration'
