# Orphan sort 2026-12-12

The orphan sort of 2026-12-12 (orphan-sort-2026-12-12) sorted the 130 basicly records that
`align.py` of the `north-star` skill named as orphans of the goal record `dev-texcu5`. Each
record went under an anchor epic of the goal or was deferred. `basicly-q50e4u4` wrote the
decisions to the tracker on 2026-12-12.

## Counts

| Decision | Records |
| --- | --- |
| Linked under `basicly-p2eti4a` | 45 |
| Linked under `basicly-bi81emt` | 35 |
| Deferred | 43 |
| Deferred, pending a move to another parent | 6 |
| Closed before the sort, no action | 1 |
| Total | 130 |

`basicly-o8p1zko` is in the `basicly-bi81emt` count; it was linked before the sort. The
closed record is `basicly-w8mc3jp`. `basicly-97p7m0m`, filed after the sort, is linked under
`basicly-p2eti4a` and is not in these counts.

## Linked under basicly-p2eti4a

`basicly-09w307c`, `basicly-14lcng7`, `basicly-3hda607`, `basicly-4c39ln0`, `basicly-4tmcbcm`,
`basicly-8dxo1j9`, `basicly-8qxcd8c`, `basicly-9m3vp3i`, `basicly-9qp7mjd`, `basicly-aclglcd`,
`basicly-b6q0drc`, `basicly-dvghvky`, `basicly-eohs6tw`, `basicly-f850kp5`, `basicly-hmmmq0f`,
`basicly-hqvv788`, `basicly-j4qglku`, `basicly-jwmiyky`, `basicly-k5ary5v`, `basicly-k7vq6yk`,
`basicly-kehl0db`, `basicly-ko7t2s0`, `basicly-kzwb2j6`, `basicly-maegm29`, `basicly-mbqmemo`,
`basicly-pil9nmw`, `basicly-pn35pgz`, `basicly-psttq8o`, `basicly-q3ig3bt`, `basicly-q9vqzxo`,
`basicly-qxbbb12`, `basicly-reiz95h`, `basicly-sxujz2l`, `basicly-t5ujhza`, `basicly-tdniz88`,
`basicly-tgbiov6`, `basicly-ti5msz2`, `basicly-uhjqjlm`, `basicly-v6y6gq4`, `basicly-vuvn3bl`,
`basicly-wdefw39`, `basicly-xbsc13t`, `basicly-xtgqt9b`, `basicly-yr9f0mq`, `basicly-zr7tb8a`

## Linked under basicly-bi81emt

`basicly-0a3hdnz`, `basicly-0we0vej`, `basicly-26gs57a`, `basicly-5afceaa`, `basicly-72iy0tx`,
`basicly-78h15ee`, `basicly-814o7on`, `basicly-98nvht0`, `basicly-aqujida`, `basicly-bhjgas`,
`basicly-dapiu21`, `basicly-dil64fg`, `basicly-dpt4vmr`, `basicly-e6i55vb`, `basicly-eg2w0gg`,
`basicly-j6y4wn6`, `basicly-jh1azjq`, `basicly-jnk75hd`, `basicly-l1jrdg7`, `basicly-l1plv2v`,
`basicly-o8p1zko`, `basicly-p0ehjs6`, `basicly-pmvarhw`, `basicly-r7bfj9r`, `basicly-s04xaa0`,
`basicly-t0mogp8`, `basicly-tn8kz71`, `basicly-u2wtkrg`, `basicly-v40zwlg`, `basicly-wfy4s37`,
`basicly-wi3rl40`, `basicly-x2aijuu`, `basicly-xwf7p9p`, `basicly-ydtqrrm`, `basicly-yob4exq`

## Deferred

`basicly-36fpj8d`, `basicly-4ej9n5`, `basicly-5hg8f8o`, `basicly-6gkg`, `basicly-6jdxldu`,
`basicly-75r0v5l`, `basicly-7ld8y6n`, `basicly-8rp0kx8`, `basicly-8sgwznb`, `basicly-c25o52c.1`,
`basicly-c5zj1i8`, `basicly-chq1t2l`, `basicly-dqando9`, `basicly-fnic2mz`, `basicly-glz5mu2`,
`basicly-hyzt5oa`, `basicly-iz2x5er`, `basicly-jr0l.13`, `basicly-jxca0bk`, `basicly-kosxhm.4`,
`basicly-l4ynypc`, `basicly-lis4`, `basicly-mmpxzny`, `basicly-mxfbual`, `basicly-n96lufo`,
`basicly-nrcds2s`, `basicly-p1ai6lu`, `basicly-pp4xvzg`, `basicly-q00poau`, `basicly-qpr2xmr.3.20`,
`basicly-qwaxbrq`, `basicly-rag5ie9`, `basicly-s1bd3s0`, `basicly-tcmy.42`, `basicly-u9wbdgd`,
`basicly-uqspf96`, `basicly-vkh0.39`, `basicly-vkh0.44`, `basicly-w06odvf`, `basicly-w77pp4c`,
`basicly-x8hwwv`, `basicly-ye1n3em`, `basicly-zqt2nvz`

## Pending a move to another parent

The tracker kit refuses to remove a parent-child edge, so these records keep their old parent
and are deferred. `basicly-92d823k` adds the command that moves them.

| Record | Old parent | Target anchor |
| --- | --- | --- |
| `basicly-8lrybo` | `basicly-vkh0` | `basicly-bi81emt` |
| `basicly-d8xgv5q` | `basicly-qpr2xmr.3` | `basicly-p2eti4a` |
| `basicly-zh80` | `basicly-ze8z` | `basicly-p2eti4a` |
| `basicly-3cy6wa0.65739` | `basicly-3cy6wa0` | `basicly-p2eti4a` |
| `basicly-ep82ws3` | `basicly-gtb19bg.43` | `basicly-bi81emt` |
| `basicly-tcmy.16` | `basicly-tcmy` | `basicly-p2eti4a` |

## Result

The `align.py` run on the full goal record exited 2: the goal record's terminal line did not
match the goal record shape. The same classification functions of `align.py`, `parents` and
`lineage`, ran on the basicly ready set and record list read after the writes:

| Measure | Value |
| --- | --- |
| Basicly ready records | 114 |
| Ready records under an anchor | 102 |
| Sorted records in the ready set | 79 |
| Sorted records that are orphans | 0 |
| Other ready orphans, not in the sort | 12 |

The 12 other orphans: `basicly-gtb19bg.2`, `basicly-gtb19bg.30.2`, `basicly-gtb19bg.30.4`, `basicly-4gtwwsw.38909`,
`basicly-4gtwwsw.64392`, `basicly-4gtwwsw.79597`, `basicly-4zsx3bk.11`, `basicly-gtb19bg.29.6`,
`basicly-gtb19bg.30206`, `basicly-gtb19bg.43.17`, `basicly-gtb19bg.69`, `basicly-uora5dm.2`.
