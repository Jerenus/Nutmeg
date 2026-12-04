#!/usr/bin/perl
# 给 launchd 作业补一个墙钟超时（本机没有 timeout / gtimeout；launchd 自己不杀超时作业，
# 一次卡死会把同一作业之后的排程全部挡住）。
#
#   /usr/bin/perl scripts/with_timeout.pl <秒> <命令> [参数…]
#
# 子进程放进自己的进程组：超时先 TERM 整组（uv run 底下的 python 一起收），10 秒后仍在就 KILL；
# 超时退出 124 并在 stderr 打一行带时间戳的 NUTMEG_FAILED。其余情况原样传回子进程退出码。
# 2026-12-04：com.nutmeg.decision.pm（17:15 临场刷板，原 OpenClaw 任务的 900 秒超时）。
use strict;
use warnings;
use POSIX qw(strftime);

my $limit = shift @ARGV;
die "usage: with_timeout.pl <seconds> <command> [args...]\n"
    unless defined $limit && $limit =~ /^\d+$/ && $limit > 0 && @ARGV;

my $pid = fork;
die "fork: $!\n" unless defined $pid;
if ($pid == 0) {
    setpgrp(0, 0);
    exec { $ARGV[0] } @ARGV or die "exec $ARGV[0]: $!\n";
}

local $SIG{ALRM} = sub {
    kill 'TERM', -$pid;
    for (1 .. 10) {
        last if waitpid($pid, POSIX::WNOHANG()) > 0;
        sleep 1;
    }
    kill 'KILL', -$pid;
    waitpid($pid, 0);
    my $stamp = strftime('%Y-%m-%dT%H:%M:%S', localtime);
    print STDERR "NUTMEG_FAILED timeout ${limit}s: @ARGV $stamp\n";
    exit 124;
};
alarm $limit;
waitpid($pid, 0);
alarm 0;
exit($? & 127 ? 128 + ($? & 127) : $? >> 8);
