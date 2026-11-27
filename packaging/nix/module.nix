# NixOS module:  imports = [ linuxblaster-control.nixosModules.default ];
#                programs.linuxblaster-control.enable = true;
self:
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.linuxblaster-control;
  package = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
in
{
  options.programs.linuxblaster-control = {
    enable = lib.mkEnableOption "Linuxblaster Control for the Sound BlasterX G6";
    loadAudioDriverEarly = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = ''
        Load snd-usb-audio from the initrd. Fixes "no sound after boot until
        replugging": the G6 falls back to USB 1.1 when no audio driver talks
        to it within about 3.5 s (see the README).
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ package ];
    services.udev.packages = [ package ];
    boot.initrd.kernelModules = lib.mkIf cfg.loadAudioDriverEarly [ "snd_usb_audio" ];
  };
}
