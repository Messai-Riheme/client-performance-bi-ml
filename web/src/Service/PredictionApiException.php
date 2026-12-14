<?php

namespace App\Service;

/**
 * Raised when the prediction API is unreachable or answers with an error.
 * The message is safe to show to the end user.
 */
final class PredictionApiException extends \RuntimeException
{
}
