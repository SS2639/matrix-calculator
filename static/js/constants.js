/** 画面が使う共有の値。文字数の上限はサーバの既定を超えない。 */

/** 行・列。サーバの MATRIX_CALC_MAX_MATRIX_DIM の既定と同じ。 */
export const MATRIX_DIM_MAX = 8;

/** セルの文字数。手入力も結果からの追加も、サーバの MATRIX_CALC_MAX_MATRIX_CELL_CHARS の既定と同じ。 */
export const CELL_MAX_LENGTH = 64;

/** 式バーのトークン1個。サーバの MATRIX_CALC_MAX_TOKEN_CONTENT_CHARS の既定と同じ。 */
export const TOKEN_CONTENT_MAX_CHARS = 128;

/** 独立変数名。サーバの MATRIX_CALC_MAX_SYMBOL_NAME_CHARS の既定と同じ。 */
export const SYMBOL_NAME_MAX_CHARS = 32;

/** 宣言できる独立変数の数。サーバの MATRIX_CALC_MAX_SYMBOL_COUNT の既定と同じ。 */
export const SYMBOL_COUNT_MAX = 32;

/** セル入力欄の見た目の幅。文字数の上限ではない。 */
export const MATRIX_CELL_MIN_CH = 6;
export const MATRIX_CELL_MAX_CH = 18;
