'GitHub-inspired theme with light and dark variants using 256-colors.'

from visidata import vd

# Colors are the nearest xterm-256 match to GitHub's Primer palette.  The
# "subtle" canvas shades are too close to the main canvas once quantized, so
# bars and the cursor row use one gray step further out to stay visible.
# Text colors are at least 4.5:1 against their background (WCAG AA), also
# where selected rows and cell notes sit on the cursor-row band; that is why
# the band is a light gray step rather than a stronger tint.

vd.themes['github_light'] = dict(
    color_default='235 black on 231 white',    # fg.default on canvas.default
    color_default_hdr='bold 235 black on 231 white',
    color_bottom_hdr='underline 235 black on 231 white',
    color_column_sep='188 on 231 white',       # border.default
    color_current_row='underline 235 black on 254',  # attrs always merge, so underline survives a selected row's bg
    color_current_col='bold',
    color_current_cell='bold 235 black on 153 cyan',  # accent.subtle; must set bg, ties lose to row/col
    color_current_hdr='bold 231 white on 26 blue',
    color_key_col='26 blue',                   # accent.fg
    color_hidden_col='241',                    # fg.muted
    color_selected_row='94 magenta on 230',    # attention.fg on attention.subtle
    color_note_row='94 magenta',
    color_note_type='26 blue',
    color_note_pending='bold 29 green',
    color_edit_cell='235 black on 195 cyan',
    color_edit_unfocused='241 on 254',
    color_error='124 red',                     # danger.fg, darkened
    color_warning='130 red',                   # severe.fg
    color_working='bold 29 green',             # success.fg
    color_status='bold 235 black on 255',
    color_top_status='underline',
    color_active_status='231 white on 26 blue',
    color_inactive_status='241 on 231 white',
    color_menu='235 black on 255',
    color_menu_active='231 white on 26 blue',
    color_menu_spec='231 white on 29 green',
    color_menu_help='italic 241 on 255',
    color_sidebar='235 black on 255',
    color_sidebar_title='bold 231 white on 26 blue',
    color_heading='bold 235 black on 222 yellow',
    color_code='235 black on 255',
    color_keystrokes='bold 235 black on 255',
    color_guide_unwritten='241 on 231 white',
    color_longname_guide='241',
    color_longname_status='235 black',
    color_aggregator='bold 235 black on 255',
    color_highlight_search='235 black on 222 yellow',
    color_highlight_status='231 white on 29 green',
    color_match='124 red',
    color_cmdpalette='235 black on 153 cyan',
    color_clickable='underline 26 blue',
    color_readonly='on 224',                   # danger.subtle
    color_add_pending='29 green',
    color_change_pending='reverse 94 magenta',
    color_delete_pending='124 red',
    color_currency_neg='124 red',
    color_status_replay='29 green',
    color_graph_hidden='188',
    plot_colors='26 29 130 98 160 132 94 241',
)

vd.themes['github_dark'] = dict(
    color_default='254 white on 233 black',    # fg.default on canvas.default
    color_default_hdr='bold 255 white on 233 black',
    color_bottom_hdr='underline 255 white on 233 black',
    color_column_sep='238 on 233 black',       # border.default
    color_current_row='255 white on 235',
    color_current_col='bold on 234',
    color_current_cell='bold 255 white on 25 blue',  # row/col bgs tie at same precedence
    color_current_hdr='bold 233 black on 69 blue',
    color_key_col='69 blue',                   # accent.fg
    color_hidden_col='246',                    # fg.muted
    color_selected_row='172 yellow',           # attention.fg
    color_note_row='172 yellow',
    color_note_type='69 blue',
    color_note_pending='bold 71 green',
    color_edit_cell='255 white on 24 blue',
    color_edit_unfocused='246 on 235',
    color_error='203 red',                     # danger.fg
    color_warning='172 yellow',
    color_working='bold 71 green',             # success.fg
    color_status='bold 254 white on 235',
    color_top_status='underline',
    color_active_status='233 black on 69 blue',
    color_inactive_status='246 on 233 black',
    color_menu='254 white on 235',
    color_menu_active='233 black on 69 blue',
    color_menu_spec='233 black on 71 green',
    color_menu_help='italic 246 on 235',
    color_sidebar='254 white on 235',
    color_sidebar_title='bold 233 black on 69 blue',
    color_heading='bold 233 black on 172 yellow',
    color_code='254 white on 236',
    color_keystrokes='bold 255 white on 236',
    color_guide_unwritten='246 on 233 black',
    color_longname_guide='246',
    color_longname_status='254 white',
    color_aggregator='bold 254 white on 235',
    color_highlight_search='233 black on 172 yellow',
    color_highlight_status='233 black on 71 green',
    color_match='203 red',
    color_cmdpalette='255 white on 24 blue',
    color_clickable='underline 69 blue',
    color_readonly='on 52',
    color_add_pending='71 green',
    color_change_pending='reverse 172 yellow',
    color_delete_pending='203 red',
    color_currency_neg='203 red',
    color_status_replay='71 green',
    color_graph_hidden='238',
    plot_colors='69 71 172 141 203 169 166 246',
)
